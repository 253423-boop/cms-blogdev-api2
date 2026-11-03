from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.controllers.errors import to_http_error
from app.db import get_session
from app.security import require_service_token
from app.services.artifacts import resolve_artifact_resource
from app.services.request_errors import RequestServiceError

router = APIRouter(dependencies=[Depends(require_service_token)])


@router.get("/artefactos/{artefacto_id}/{ruta:path}")
def get_artefacto(artefacto_id: str, ruta: str, session: Session = Depends(get_session)) -> FileResponse:
    try:
        file_path, media_type = resolve_artifact_resource(session, artefacto_id, ruta)
    except RequestServiceError as error:
        raise to_http_error(error) from error
    response = FileResponse(file_path, media_type=media_type)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
