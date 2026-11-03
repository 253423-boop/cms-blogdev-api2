import mimetypes
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.repository.artifacts import ArtifactRepository
from app.schemas import validate_artifact_id
from app.services.request_errors import RequestServiceError


def resolve_artifact_resource(session: Session, artefacto_id: str, ruta: str) -> tuple[Path, str]:
    try:
        validate_artifact_id(artefacto_id)
    except ValueError as error:
        raise RequestServiceError(404, "ARTEFACTO_NO_ENCONTRADO", "Artefacto no encontrado.") from error
    artifact = ArtifactRepository(session).get(artefacto_id)
    if artifact is None:
        raise RequestServiceError(404, "ARTEFACTO_NO_ENCONTRADO", "Artefacto no encontrado.")
    requested = Path(ruta)
    if not ruta or requested.is_absolute() or ".." in requested.parts:
        raise RequestServiceError(404, "RECURSO_NO_ENCONTRADO", "Recurso no encontrado.")
    storage_root = get_settings().artifact_storage_path.resolve()
    base = (storage_root / artifact.ruta_relativa).resolve()
    file_path = (base / requested).resolve()
    if storage_root not in base.parents and base != storage_root:
        raise RequestServiceError(404, "RECURSO_NO_ENCONTRADO", "Recurso no encontrado.")
    if base not in file_path.parents or not file_path.is_file():
        raise RequestServiceError(404, "RECURSO_NO_ENCONTRADO", "Recurso no encontrado.")
    return file_path, mimetypes.guess_type(file_path.name)[0] or artifact.tipo_contenido
