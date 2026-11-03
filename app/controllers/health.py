from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers.errors import to_http_error
from app.db import get_session
from app.schemas import SaludSalida
from app.services.health import health_check
from app.services.request_errors import RequestServiceError

router = APIRouter()


@router.get("/health", response_model=SaludSalida)
def health(session: Session = Depends(get_session)) -> SaludSalida:
    try:
        health_check(session)
    except RequestServiceError as error:
        raise to_http_error(error) from error
    return SaludSalida(estado="ok")
