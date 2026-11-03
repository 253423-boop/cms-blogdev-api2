import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.leases import LeaseHeartbeat, LeaseLostError
from app.models import Artefacto, Generacion
from app.schemas import EstadoConstruccion, normalize_callback_error


class GenerationRepository:
    def __init__(self, session: Session, worker_id: str, lease_seconds: int):
        self.session = session
        self.worker_id = worker_id
        self.lease_seconds = lease_seconds

    def claim(self) -> tuple[Generacion | None, int]:
        now = datetime.now(timezone.utc)
        statement = select(Generacion).where(
            or_(
                Generacion.estado == EstadoConstruccion.PENDIENTE,
                (Generacion.estado == EstadoConstruccion.EN_PROCESO) & (Generacion.reclamada_hasta < now),
                ((Generacion.estado == EstadoConstruccion.GENERADA) | (Generacion.estado == EstadoConstruccion.FALLIDA))
                & (Generacion.callback_confirmado.is_(False)),
            )
        ).order_by(Generacion.creado_en).with_for_update(skip_locked=True)
        generation = self.session.execute(statement).scalars().first()
        if not generation:
            return None, 0
        if generation.estado not in {EstadoConstruccion.GENERADA, EstadoConstruccion.FALLIDA}:
            generation.estado = EstadoConstruccion.EN_PROCESO
        generation.reclamante_id = self.worker_id
        generation.reclamada_hasta = now + timedelta(seconds=self.lease_seconds)
        generation.fencing_token += 1
        self.session.commit()
        return generation, generation.fencing_token

    def get(self, solicitud_id: uuid.UUID) -> Generacion | None:
        return self.session.get(Generacion, solicitud_id)

    def finish(self, solicitud_id: uuid.UUID, fence: int, state: EstadoConstruccion, artifact: Artefacto | None, failure: str | None) -> None:
        generation = self.locked(solicitud_id, fence)
        generation.estado = state
        if artifact:
            generation.artefacto_id = artifact.artefacto_id
            generation.checksum_artefacto = artifact.checksum_artefacto
        else:
            generation.detalle_error = failure
            generation.ultimo_error = normalize_callback_error(failure) or "Error de construcción."
        self.session.commit()

    def confirm_callback(self, solicitud_id: uuid.UUID, fence: int) -> None:
        generation = self.locked(solicitud_id, fence)
        generation.callback_confirmado = True
        generation.reclamada_hasta = None
        self.session.commit()

    def locked(self, solicitud_id: uuid.UUID, fence: int) -> Generacion:
        now = datetime.now(timezone.utc)
        generation = self.session.execute(
            select(Generacion).where(
                Generacion.solicitud_id == solicitud_id,
                Generacion.fencing_token == fence,
                Generacion.reclamante_id == self.worker_id,
                Generacion.reclamada_hasta > now,
            ).with_for_update()
        ).scalar_one_or_none()
        if not generation:
            raise LeaseLostError("El lease fue perdido antes de persistir el resultado.")
        return generation

    def heartbeat(self, solicitud_id: uuid.UUID, fence: int) -> LeaseHeartbeat:
        bind = self.session.get_bind()

        def renew() -> bool:
            with Session(bind=bind) as renewal_session:
                result = renewal_session.execute(
                    update(Generacion).where(
                        Generacion.solicitud_id == solicitud_id,
                        Generacion.fencing_token == fence,
                        Generacion.reclamante_id == self.worker_id,
                        Generacion.reclamada_hasta > datetime.now(timezone.utc),
                    ).values(reclamada_hasta=datetime.now(timezone.utc) + timedelta(seconds=self.lease_seconds))
                )
                renewal_session.commit()
                return result.rowcount == 1

        return LeaseHeartbeat(renew, self.lease_seconds)
