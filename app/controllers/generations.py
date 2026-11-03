import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.controllers.errors import to_http_error
from app.db import get_session
from app.schemas import GeneracionEntrada, GeneracionSalida
from app.security import require_service_token
from app.services.generation_requests import create_generation, get_generation
from app.services.request_errors import RequestServiceError

router = APIRouter(dependencies=[Depends(require_service_token)])


@router.post("/generaciones", response_model=GeneracionSalida, status_code=status.HTTP_202_ACCEPTED)
def create_generacion(
    payload: GeneracionEntrada, response: Response, session: Session = Depends(get_session)
) -> GeneracionSalida:
    try:
        generation, repeated = create_generation(session, payload)
    except RequestServiceError as error:
        raise to_http_error(error) from error
    if repeated:
        response.status_code = status.HTTP_200_OK
    return GeneracionSalida.model_validate(generation)


@router.get("/generaciones/{solicitud_id}", response_model=GeneracionSalida)
def get_generacion(solicitud_id: uuid.UUID, session: Session = Depends(get_session)) -> GeneracionSalida:
    try:
        return GeneracionSalida.model_validate(get_generation(session, solicitud_id))
    except RequestServiceError as error:
        raise to_http_error(error) from error
