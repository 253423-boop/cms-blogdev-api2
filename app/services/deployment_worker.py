import logging
import threading
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.integrations.api1 import Api1Client
from app.config import Settings, get_settings
from app.leases import LeaseLostError
from app.repository.artifacts import ArtifactRepository
from app.repository.deployments import DeploymentRepository
from app.schemas import EstadoDespliegue, ResultadoDespliegueApi1, normalize_callback_error
from app.integrations.vercel import AmbiguousDeploymentError, VercelError, VercelHttpAdapter

logger = logging.getLogger(__name__)


class DeploymentWorker:
    def __init__(self, settings: Settings | None = None, api1: Api1Client | None = None, vercel: VercelHttpAdapter | None = None):
        self.settings = settings or get_settings()
        self.api1 = api1 or Api1Client(self.settings.api1_base_url, self.settings.api1_service_token)
        self.vercel = vercel

    def run_once(self, session: Session) -> bool:
        deployment, fence = self._claim(session)
        if not deployment:
            return False
        try:
            with self._heartbeat(session, deployment.orden_id, fence) as heartbeat:
                if deployment.estado in {EstadoDespliegue.DESPLEGADA, EstadoDespliegue.FALLIDA}:
                    return self._callback(session, deployment, fence)
                self._authorize(deployment)
                vercel, site_config = self._vercel_for(deployment)
                if deployment.despliegue_externo_id:
                    return self._reconcile(session, deployment, fence, vercel, site_config)
                artifact_root = self._artifact_root(session, deployment.artefacto_id)
                created = vercel.create_deployment(artifact_root)
                heartbeat.ensure_owned()
                self._record_external_id(session, deployment.orden_id, fence, created.deployment_id)
                if created.state == "READY":
                    self._finish_ready(session, deployment.orden_id, fence, created, site_config)
                    return self._callback(session, self._repository(session).get(deployment.orden_id), fence)
                if created.state in {"ERROR", "CANCELED"}:
                    self._finish(session, deployment.orden_id, fence, EstadoDespliegue.FALLIDA, None, "Vercel terminó el despliegue con error.")
                    return self._callback(session, self._repository(session).get(deployment.orden_id), fence)
                return True
        except LeaseLostError:
            logger.warning("Lease perdido para despliegue %s", deployment.orden_id)
            return False
        except AmbiguousDeploymentError as exc:
            # No external id exists to reconcile; preserve the editorial lock and require manual reconciliation.
            self._note_uncertain(session, deployment.orden_id, fence, str(exc), retry=False)
            logger.warning("Resultado ambiguo para orden %s; no se repetirá POST a Vercel", deployment.orden_id)
            return True
        except (VercelError, ValueError) as exc:
            self._finish(session, deployment.orden_id, fence, EstadoDespliegue.FALLIDA, None, str(exc))
            return self._callback(session, self._repository(session).get(deployment.orden_id), fence)
        except Exception:
            logger.exception("Falló el procesamiento de despliegue %s", deployment.orden_id)
            self._note_uncertain(session, deployment.orden_id, fence, "Error interno durante reconciliación; requiere revisión.", retry=True)
            return True

    def _repository(self, session: Session) -> DeploymentRepository:
        return DeploymentRepository(session, self.settings.worker_id, self.settings.lease_seconds)

    def _authorize(self, deployment) -> None:
        authorization = self.api1.deployment_authorization(deployment.orden_id)
        expected = {"orden_id": str(deployment.orden_id), "sitio_id": str(deployment.sitio_id),
                    "revision_sitio": deployment.revision_sitio, "artefacto_id": str(deployment.artefacto_id)}
        if {key: str(authorization[key]) if key != "revision_sitio" else authorization[key] for key in expected} != expected:
            raise ValueError("La autorización vigente de API 1 no corresponde a la orden recibida.")

    def _vercel_for(self, deployment) -> tuple[VercelHttpAdapter, dict[str, str]]:
        config = self.settings.vercel_site_config(deployment.sitio_id)
        self.settings.validate_vercel_urls(config["vercel_target_url"])
        if self.vercel is not None:
            return self.vercel, config
        return VercelHttpAdapter(self.settings.vercel_api_base_url, self.settings.vercel_token,
                                 config["vercel_project_id"], config["vercel_target_url"],
                                 team_id=config.get("vercel_team_id")), config

    def _artifact_root(self, session: Session, artifact_id: UUID) -> Path:
        artifact = ArtifactRepository(session).get(artifact_id)
        if not artifact:
            raise ValueError("El artefacto autorizado no existe localmente.")
        root = (self.settings.artifact_storage_path.resolve() / artifact.ruta_relativa).resolve()
        if not root.is_dir() or self.settings.artifact_storage_path.resolve() not in root.parents:
            raise ValueError("El artefacto autorizado no está disponible en almacenamiento privado.")
        return root

    def _reconcile(self, session: Session, deployment, fence: int, vercel: VercelHttpAdapter, config: dict[str, str]) -> bool:
        result = vercel.get_deployment(deployment.despliegue_externo_id)
        if result.state == "READY":
            self._finish_ready(session, deployment.orden_id, fence, result, config)
            return self._callback(session, self._repository(session).get(deployment.orden_id), fence)
        if result.state in {"ERROR", "CANCELED"}:
            self._finish(session, deployment.orden_id, fence, EstadoDespliegue.FALLIDA, None, "Vercel terminó el despliegue con error.")
            return self._callback(session, self._repository(session).get(deployment.orden_id), fence)
        self._note_uncertain(session, deployment.orden_id, fence, "Vercel aún no está READY; se reconciliará antes de cualquier acción.", retry=True)
        return True

    def _claim(self, session: Session):
        return self._repository(session).claim()

    def _record_external_id(self, session: Session, orden_id: UUID, fence: int, external_id: str) -> None:
        self._repository(session).record_external_id(orden_id, fence, external_id)

    def _note_uncertain(self, session: Session, orden_id: UUID, fence: int, message: str, retry: bool) -> None:
        self._repository(session).note_uncertain(orden_id, fence, message, retry)

    def _finish_ready(self, session: Session, orden_id: UUID, fence: int, result, config: dict[str, str]) -> None:
        if result.project_id != config["vercel_project_id"] or config["vercel_target_url"].rstrip("/") not in result.urls:
            self._finish(session, orden_id, fence, EstadoDespliegue.FALLIDA, None, "Vercel no confirmó el destino HTTPS configurado.")
            return
        self._repository(session).finish_ready(orden_id, fence, result, config["vercel_target_url"])

    def _finish(self, session: Session, orden_id: UUID, fence: int, state: EstadoDespliegue, external_id: str | None, failure: str | None) -> None:
        self._repository(session).finish(orden_id, fence, state, external_id, failure)

    def _locked(self, session: Session, orden_id: UUID, fence: int):
        return self._repository(session).locked(orden_id, fence)

    def _callback(self, session: Session, deployment, fence: int) -> bool:
        payload = {
            "solicitud_id": deployment.solicitud_id,
            "sitio_id": deployment.sitio_id,
            "revision_sitio": deployment.revision_sitio,
            "artefacto_id": deployment.artefacto_id,
            "estado": deployment.estado,
        }
        if deployment.estado == EstadoDespliegue.DESPLEGADA:
            payload.update(
                despliegue_externo_id=deployment.despliegue_externo_id,
                estado_vercel=deployment.estado_vercel,
                destino_activado=deployment.destino_activado,
            )
        else:
            payload["ultimo_error"] = normalize_callback_error(deployment.ultimo_error)
        validated = ResultadoDespliegueApi1.model_validate(payload)
        self.api1.report_deployment(deployment.orden_id, validated.model_dump(mode="json"))
        self._repository(session).confirm_callback(deployment.orden_id, fence)
        return True

    def _heartbeat(self, session: Session, orden_id: UUID, fence: int):
        return self._repository(session).heartbeat(orden_id, fence)

    def run_forever(self, stop_event: threading.Event | None = None) -> None:
        from app.db import get_session_factory

        stop_event = stop_event or threading.Event()
        factory = get_session_factory()
        while not stop_event.is_set():
            try:
                with factory() as session:
                    self.run_once(session)
            except Exception:
                logger.exception("Error no controlado en worker de despliegue")
            stop_event.wait(self.settings.worker_poll_interval_seconds)
