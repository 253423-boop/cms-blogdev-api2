import hashlib
import json

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Generacion
from app.repository.generation_requests import GenerationRequestRepository
from app.schemas import EstadoConstruccion, GeneracionEntrada
from app.services.request_errors import RequestServiceError


def fingerprint(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def create_generation(session: Session, payload: GeneracionEntrada) -> tuple[Generacion, bool]:
    repository = GenerationRequestRepository(session)
    request_fingerprint = fingerprint(payload.model_dump(mode="json"))
    existing = repository.get(payload.solicitud_id)
    if existing is not None:
        if existing.huella_peticion != request_fingerprint:
            raise RequestServiceError(409, "IDEMPOTENCIA_EN_CONFLICTO", "solicitud_id ya existe con otra solicitud.")
        return existing, True

    generation = Generacion(
        **payload.model_dump(), estado=EstadoConstruccion.PENDIENTE, huella_peticion=request_fingerprint
    )
    repository.add(generation)
    try:
        repository.commit()
    except IntegrityError as error:
        repository.rollback()
        existing = repository.get(payload.solicitud_id)
        if existing is not None:
            if existing.huella_peticion != request_fingerprint:
                raise RequestServiceError(409, "IDEMPOTENCIA_EN_CONFLICTO", "solicitud_id ya existe con otra solicitud.") from error
            return existing, True
        raise RequestServiceError(500, "PERSISTENCIA_FALLIDA", "No se pudo registrar la generacion.") from error
    repository.refresh(generation)
    return generation, False


def get_generation(session: Session, solicitud_id) -> Generacion:
    generation = GenerationRequestRepository(session).get(solicitud_id)
    if generation is None:
        raise RequestServiceError(404, "GENERACION_NO_ENCONTRADA", "Generación no encontrada.")
    return generation
