import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Artefacto


class ArtifactRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, artifact_id: uuid.UUID | str) -> Artefacto | None:
        return self.session.get(Artefacto, artifact_id)

    def get_or_create(self, checksum: str, sitio_id: uuid.UUID, revision_sitio: int) -> Artefacto:
        artifact = self.session.execute(
            select(Artefacto).where(Artefacto.checksum_artefacto == checksum)
        ).scalar_one_or_none()
        if artifact is None:
            artifact = Artefacto(
                artefacto_id=str(uuid.uuid4()),
                checksum_artefacto=checksum,
                ruta_relativa=checksum,
                tipo_contenido="application/octet-stream",
                sitio_id=sitio_id,
                revision_sitio=revision_sitio,
            )
            self.session.add(artifact)
        return artifact
