from contextlib import asynccontextmanager
import logging
import threading
import uuid

from fastapi import FastAPI, Request

from app.config import get_settings
from app.controllers.artifacts import get_artefacto, router as artifacts_router
from app.controllers.deployments import create_despliegue, get_despliegue, router as deployments_router
from app.controllers.generations import create_generacion, get_generacion, router as generations_router
from app.controllers.health import health, router as health_router
from app.services.deployment_worker import DeploymentWorker
from app.services.generation_worker import GenerationWorker

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    stop_event = threading.Event()
    generation_thread: threading.Thread | None = None
    deployment_thread: threading.Thread | None = None

    if getattr(settings, "start_workers", True):
        existing_gen = getattr(app.state, "generation_worker_thread", None)
        if existing_gen is None or not existing_gen.is_alive():
            gen_worker = GenerationWorker(settings=settings)
            generation_thread = threading.Thread(
                target=gen_worker.run_forever,
                kwargs={"stop_event": stop_event},
                name="generation-worker",
                daemon=True,
            )
            generation_thread.start()
            app.state.generation_worker_thread = generation_thread
            logger.info("event=generation_worker_lifespan_started thread=%s", generation_thread.name)

        existing_dep = getattr(app.state, "deployment_worker_thread", None)
        if existing_dep is None or not existing_dep.is_alive():
            dep_worker = DeploymentWorker(settings=settings)
            deployment_thread = threading.Thread(
                target=dep_worker.run_forever,
                kwargs={"stop_event": stop_event},
                name="deployment-worker",
                daemon=True,
            )
            deployment_thread.start()
            app.state.deployment_worker_thread = deployment_thread
            logger.info("event=deployment_worker_lifespan_started thread=%s", deployment_thread.name)

        app.state.workers_stop_event = stop_event

    try:
        yield
    finally:
        active_stop = getattr(app.state, "workers_stop_event", stop_event)
        if active_stop is not None:
            active_stop.set()
        for thread_attr in ("generation_worker_thread", "deployment_worker_thread"):
            thread = getattr(app.state, thread_attr, None)
            if thread is not None and thread.is_alive():
                thread.join(timeout=5.0)
                logger.info("event=worker_lifespan_stopped thread=%s", thread.name)


def create_app() -> FastAPI:
    application = FastAPI(title="CMS BlogDev API 2", version="0.1.0", lifespan=lifespan)

    @application.middleware("http")
    async def correlation_id(request: Request, call_next):
        correlation = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation
        return response

    application.include_router(health_router)
    application.include_router(generations_router)
    application.include_router(deployments_router)
    application.include_router(artifacts_router)
    return application


app = create_app()

__all__ = [
    "app",
    "create_app",
    "create_despliegue",
    "create_generacion",
    "get_artefacto",
    "get_despliegue",
    "get_generacion",
    "health",
    "lifespan",
]
