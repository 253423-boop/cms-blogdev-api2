from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.leases import LeaseHeartbeat, LeaseLostError
from app.models import Despliegue
from app.schemas import EstadoDespliegue, normalize_callback_error


class DeploymentRepository:
    def __init__(self, session: Session, worker_id: str, lease_seconds: int):
        self.session = session
        self.worker_id = worker_id
        self.lease_seconds = lease_seconds

    def claim(self) -> tuple[Despliegue | None, int]:
        now = datetime.now(timezone.utc)
        statement = select(Despliegue).where(or_(
            Despliegue.estado == EstadoDespliegue.PENDIENTE,
            and_(Despliegue.estado == EstadoDespliegue.EN_PROCESO, Despliegue.reclamada_hasta < now),
            and_(Despliegue.estado.in_([EstadoDespliegue.DESPLEGADA, EstadoDespliegue.FALLIDA]), Despliegue.callback_confirmado.is_(False)),
        )).order_by(Despliegue.creado_en).with_for_update(skip_locked=True)
        deployment = self.session.execute(statement).scalars().first()
        if not deployment:
            return None, 0
        if deployment.estado not in {EstadoDespliegue.DESPLEGADA, EstadoDespliegue.FALLIDA}:
            deployment.estado = EstadoDespliegue.EN_PROCESO
        deployment.reclamante_id = self.worker_id
        deployment.reclamada_hasta = now + timedelta(seconds=self.lease_seconds)
        deployment.fencing_token += 1
        self.session.commit()
        return deployment, deployment.fencing_token

    def get(self, orden_id: UUID) -> Despliegue | None:
        return self.session.get(Despliegue, orden_id)

    def record_external_id(self, orden_id: UUID, fence: int, external_id: str) -> None:
        deployment = self.locked(orden_id, fence)
        deployment.despliegue_externo_id = external_id
        deployment.estado_vercel = None
        deployment.destino_activado = None
        deployment.ultimo_error = None
        self.session.commit()

    def note_uncertain(self, orden_id: UUID, fence: int, message: str, retry: bool) -> None:
        deployment = self.locked(orden_id, fence)
        deployment.detalle_error = message
        deployment.ultimo_error = normalize_callback_error(message)
        deployment.reclamada_hasta = (datetime.now(timezone.utc) + timedelta(seconds=self.lease_seconds)) if retry else None
        self.session.commit()

    def finish_ready(self, orden_id: UUID, fence: int, result, destination: str) -> None:
        deployment = self.locked(orden_id, fence)
        deployment.estado = EstadoDespliegue.DESPLEGADA
        deployment.despliegue_externo_id = result.deployment_id
        deployment.vercel_proyecto_id = result.project_id
        deployment.estado_vercel = "READY"
        deployment.destino_activado = destination
        deployment.ultimo_error = None
        deployment.detalle_error = None
        self.session.commit()

    def finish(self, orden_id: UUID, fence: int, state: EstadoDespliegue, external_id: str | None, failure: str | None) -> None:
        deployment = self.locked(orden_id, fence)
        deployment.estado = state
        deployment.despliegue_externo_id = external_id
        deployment.estado_vercel = None
        deployment.destino_activado = None
        deployment.detalle_error = failure
        deployment.ultimo_error = normalize_callback_error(failure)
        self.session.commit()

    def confirm_callback(self, orden_id: UUID, fence: int) -> None:
        deployment = self.locked(orden_id, fence)
        deployment.callback_confirmado = True
        deployment.reclamada_hasta = None
        self.session.commit()

    def locked(self, orden_id: UUID, fence: int) -> Despliegue:
        deployment = self.session.execute(
            select(Despliegue).where(
                Despliegue.orden_id == orden_id,
                Despliegue.fencing_token == fence,
                Despliegue.reclamante_id == self.worker_id,
                Despliegue.reclamada_hasta > datetime.now(timezone.utc),
            ).with_for_update()
        ).scalar_one_or_none()
        if not deployment:
            raise LeaseLostError("El lease fue perdido antes de persistir el resultado.")
        return deployment

    def heartbeat(self, orden_id: UUID, fence: int) -> LeaseHeartbeat:
        bind = self.session.get_bind()

        def renew() -> bool:
            with Session(bind=bind) as renewal_session:
                result = renewal_session.execute(
                    update(Despliegue).where(
                        Despliegue.orden_id == orden_id,
                        Despliegue.fencing_token == fence,
                        Despliegue.reclamante_id == self.worker_id,
                        Despliegue.reclamada_hasta > datetime.now(timezone.utc),
                    ).values(reclamada_hasta=datetime.now(timezone.utc) + timedelta(seconds=self.lease_seconds))
                )
                renewal_session.commit()
                return result.rowcount == 1

        return LeaseHeartbeat(renew, self.lease_seconds)
