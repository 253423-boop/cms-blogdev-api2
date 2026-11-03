import uuid

from sqlalchemy.orm import Session

from app.models import Generacion


class GenerationRequestRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, solicitud_id: uuid.UUID) -> Generacion | None:
        return self.session.get(Generacion, solicitud_id)

    def add(self, generation: Generacion) -> None:
        self.session.add(generation)

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

    def refresh(self, generation: Generacion) -> None:
        self.session.refresh(generation)
