import logging
import threading
import uuid

from sqlalchemy.orm import Session

from app.integrations.api1 import Api1Client
from app.integrations.builder import AstroBuilder, BuildError, persist_artifact
from app.config import Settings, get_settings
from app.db import get_session_factory
from app.leases import LeaseLostError
from app.repository.artifacts import ArtifactRepository
from app.repository.generations import GenerationRepository
from app.schemas import EstadoConstruccion, ResultadoConstruccionApi1, normalize_callback_error

logger = logging.getLogger(__name__)


class GenerationWorker:
    def __init__(self, settings: Settings | None = None, api1: Api1Client | None = None, builder: AstroBuilder | None = None):
        self.settings = settings or get_settings()
        self.api1 = api1 or Api1Client(self.settings.api1_base_url, self.settings.api1_service_token)
        self.builder = builder or AstroBuilder(self.settings.astro_project_path, self.settings.astro_command)

    def run_once(self, session: Session) -> bool:
        generation, fence = self._claim(session)
        if not generation:
            return False
        try:
            with self._heartbeat(session, generation.solicitud_id, fence) as heartbeat:
                if generation.estado not in {EstadoConstruccion.GENERADA, EstadoConstruccion.FALLIDA}:
                    snapshot = self.api1.export_snapshot(generation.sitio_id, generation.revision_sitio)
                    config = self.settings.site_config(generation.sitio_id)
                    if config is None:
                        raise BuildError("No hay configuración estática registrada para sitio_id.")
                    workspace, checksum = self.builder.build(snapshot["snapshot_publico"], config)
                    heartbeat.ensure_owned()
                    persist_artifact(self.settings.artifact_storage_path.resolve(), workspace, checksum)
                    artifact = ArtifactRepository(session).get_or_create(checksum, generation.sitio_id, generation.revision_sitio)
                    self._finish(session, generation.solicitud_id, fence, EstadoConstruccion.GENERADA, artifact, None)
                return self._callback(session, self._repository(session).get(generation.solicitud_id), fence)
        except LeaseLostError:
            logger.warning("Lease perdido para generación %s", generation.solicitud_id)
            return False
        except Exception as exc:
            logger.exception("Falló la generación %s", generation.solicitud_id)
            self._finish(session, generation.solicitud_id, fence, EstadoConstruccion.FALLIDA, None, str(exc))
        return self._callback(session, self._repository(session).get(generation.solicitud_id), fence)

    def _repository(self, session: Session) -> GenerationRepository:
        return GenerationRepository(session, self.settings.worker_id, self.settings.lease_seconds)

    def _claim(self, session: Session):
        return self._repository(session).claim()

    def _finish(self, session: Session, solicitud_id: uuid.UUID, fence: int, state: EstadoConstruccion, artifact, failure: str | None) -> None:
        self._repository(session).finish(solicitud_id, fence, state, artifact, failure)

    def _callback(self, session: Session, generation, fence: int) -> bool:
        payload = {
            "sitio_id": generation.sitio_id,
            "revision_sitio": generation.revision_sitio,
            "estado": generation.estado,
        }
        if generation.estado == EstadoConstruccion.GENERADA:
            payload.update(artefacto_id=str(generation.artefacto_id), checksum_artefacto=generation.checksum_artefacto)
        else:
            payload["ultimo_error"] = normalize_callback_error(generation.ultimo_error)
        validated = ResultadoConstruccionApi1.model_validate(payload)
        self.api1.report_generation(generation.solicitud_id, validated.model_dump(mode="json"))
        self._repository(session).confirm_callback(generation.solicitud_id, fence)
        return True

    def _locked(self, session: Session, solicitud_id: uuid.UUID, fence: int):
        return self._repository(session).locked(solicitud_id, fence)

    def _heartbeat(self, session: Session, solicitud_id: uuid.UUID, fence: int):
        return self._repository(session).heartbeat(solicitud_id, fence)

    def run_forever(self, stop_event: threading.Event | None = None) -> None:
        stop_event = stop_event or threading.Event()
        factory = get_session_factory()
        while not stop_event.is_set():
            try:
                with factory() as session:
                    self.run_once(session)
            except Exception:
                logger.exception("Error no controlado en worker de generación")
            stop_event.wait(self.settings.worker_poll_interval_seconds)
