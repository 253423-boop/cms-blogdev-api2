import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Despliegue, Generacion
from app.schemas import EstadoDespliegue


class DeploymentRequestRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, orden_id: uuid.UUID) -> Despliegue | None:
        return self.session.get(Despliegue, orden_id)

    def get_generation(self, solicitud_id: uuid.UUID) -> Generacion | None:
        return self.session.get(Generacion, solicitud_id)

    def active_for_site(self, sitio_id: uuid.UUID) -> uuid.UUID | None:
        return self.session.execute(
            select(Despliegue.orden_id).where(
                Despliegue.sitio_id == sitio_id,
                Despliegue.estado.in_([EstadoDespliegue.PENDIENTE, EstadoDespliegue.EN_PROCESO]),
            )
        ).scalar_one_or_none()

    def add(self, deployment: Despliegue) -> None:
        self.session.add(deployment)

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

    def refresh(self, deployment: Despliegue) -> None:
        self.session.refresh(deployment)
