from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Despliegue
from app.repository.deployment_requests import DeploymentRequestRepository
from app.schemas import DespliegueEntrada, EstadoConstruccion, EstadoDespliegue
from app.services.generation_requests import fingerprint
from app.services.request_errors import RequestServiceError


def create_deployment(session: Session, payload: DespliegueEntrada) -> tuple[Despliegue, bool]:
    repository = DeploymentRequestRepository(session)
    request_fingerprint = fingerprint(payload.model_dump(mode="json"))
    existing = repository.get(payload.orden_id)
    if existing is not None:
        if existing.huella_peticion != request_fingerprint:
            raise RequestServiceError(409, "IDEMPOTENCIA_EN_CONFLICTO", "orden_id ya existe con otra solicitud.")
        return existing, True

    generation = repository.get_generation(payload.solicitud_id)
    if generation is None:
        raise RequestServiceError(404, "GENERACION_NO_ENCONTRADA", "Generación no encontrada.")
    if generation.sitio_id != payload.sitio_id or generation.revision_sitio != payload.revision_sitio:
        raise RequestServiceError(409, "CORRELACION_INVALIDA", "La orden no corresponde a la generación.")
    if generation.estado != EstadoConstruccion.GENERADA or generation.artefacto_id != payload.artefacto_id:
        raise RequestServiceError(409, "ARTEFACTO_NO_DISPONIBLE", "La orden debe referir el artefacto generado exacto.")
    if repository.active_for_site(payload.sitio_id) is not None:
        raise RequestServiceError(409, "DESPLIEGUE_EN_CURSO", "Ya hay una activación en curso para el sitio.")

    deployment = Despliegue(
        **payload.model_dump(), estado=EstadoDespliegue.PENDIENTE, huella_peticion=request_fingerprint
    )
    repository.add(deployment)
    try:
        repository.commit()
    except IntegrityError as error:
        repository.rollback()
        raise RequestServiceError(409, "IDEMPOTENCIA_EN_CONFLICTO", "orden_id ya existe con otra solicitud.") from error
    repository.refresh(deployment)
    return deployment, False


def get_deployment(session: Session, orden_id) -> Despliegue:
    deployment = DeploymentRequestRepository(session).get(orden_id)
    if deployment is None:
        raise RequestServiceError(404, "DESPLIEGUE_NO_ENCONTRADO", "Despliegue no encontrado.")
    return deployment
