import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.controllers.errors import to_http_error
from app.db import get_session
from app.schemas import DespliegueEntrada, DespliegueSalida
from app.security import require_service_token
from app.services.deployment_requests import create_deployment, get_deployment
from app.services.request_errors import RequestServiceError

router = APIRouter(dependencies=[Depends(require_service_token)])


@router.post("/despliegues", response_model=DespliegueSalida, status_code=status.HTTP_202_ACCEPTED)
def create_despliegue(
    payload: DespliegueEntrada, response: Response, session: Session = Depends(get_session)
) -> DespliegueSalida:
    try:
        deployment, repeated = create_deployment(session, payload)
    except RequestServiceError as error:
        raise to_http_error(error) from error
    if repeated:
        response.status_code = status.HTTP_200_OK
    return DespliegueSalida.model_validate(deployment)


@router.get("/despliegues/{orden_id}", response_model=DespliegueSalida)
def get_despliegue(orden_id: uuid.UUID, session: Session = Depends(get_session)) -> DespliegueSalida:
    try:
        return DespliegueSalida.model_validate(get_deployment(session, orden_id))
    except RequestServiceError as error:
        raise to_http_error(error) from error
