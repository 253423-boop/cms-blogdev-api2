import uuid

from fastapi import FastAPI, Request

from app.controllers.artifacts import get_artefacto, router as artifacts_router
from app.controllers.deployments import create_despliegue, get_despliegue, router as deployments_router
from app.controllers.generations import create_generacion, get_generacion, router as generations_router
from app.controllers.health import health, router as health_router

app = FastAPI(title="CMS BlogDev API 2", version="0.1.0")


@app.middleware("http")
async def correlation_id(request: Request, call_next):
    correlation = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation
    return response


app.include_router(health_router)
app.include_router(generations_router)
app.include_router(deployments_router)
app.include_router(artifacts_router)


__all__ = [
    "app",
    "create_despliegue",
    "create_generacion",
    "get_artefacto",
    "get_despliegue",
    "get_generacion",
    "health",
]
