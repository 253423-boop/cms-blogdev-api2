import base64
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx


class VercelError(RuntimeError):
    pass


class AmbiguousDeploymentError(VercelError):
    """The provider may have accepted the request, so it must never be submitted again."""

class VercelUploadLimitError(VercelError):
    pass



@dataclass(frozen=True)
class VercelDeployment:
    deployment_id: str
    state: str
    url: str | None = None
    project_id: str | None = None
    urls: tuple[str, ...] = ()


class VercelHttpAdapter:
    """Minimal Vercel REST adapter; credentials stay exclusively in the worker process."""

    MAX_INLINE_FILE_BYTES = 4 * 1024 * 1024
    MAX_INLINE_ARTIFACT_BYTES = 45 * 1024 * 1024

    def __init__(self, api_base_url: str, token: str, project_id: str, target_url: str, http_client: httpx.Client | None = None, team_id: str | None = None):
        if not token or not project_id:
            raise ValueError("La configuración de Vercel está incompleta.")
        self._require_https(api_base_url)
        self._require_https(target_url)
        self._client = http_client or httpx.Client(base_url=api_base_url.rstrip("/"), timeout=30.0, trust_env=False)
        self._headers = {"Authorization": f"Bearer {token}"}
        self._project_id = project_id
        self._target_url = target_url
        self._team_id = team_id

    def create_deployment(self, artifact_root: Path) -> VercelDeployment:
        files = []
        total_size = 0
        for path in sorted(artifact_root.rglob("*")):
            if path.is_file():
                size = path.stat().st_size
                total_size += size
                if size > self.MAX_INLINE_FILE_BYTES or total_size > self.MAX_INLINE_ARTIFACT_BYTES:
                    raise VercelUploadLimitError("El artefacto excede el límite de carga inline; requiere carga por SHA autorizada.")
                files.append({"file": path.relative_to(artifact_root).as_posix(), "data": base64.b64encode(path.read_bytes()).decode("ascii"), "encoding": "base64"})
        try:
            response = self._client.post("/v13/deployments", headers=self._headers, json={
                "name": self._project_id, "project": self._project_id, "target": "production", "files": files,
                "meta": {"api2_destination": self._target_url},
            }, params={"teamId": self._team_id} if self._team_id else None)
        except httpx.RequestError as exc:
            raise AmbiguousDeploymentError("No se pudo determinar si Vercel recibió el POST.") from exc
        if response.status_code >= 500:
            raise AmbiguousDeploymentError(f"Vercel respondió {response.status_code}; el POST no se repetirá.")
        if response.status_code >= 400:
            raise VercelError(f"Vercel rechazó el despliegue ({response.status_code}).")
        deployment = self._parse(response.json())
        if deployment.state == "READY" and self._target_url.rstrip("/") not in deployment.urls:
            import time
            for _ in range(6):
                time.sleep(1)
                try:
                    rechecked = self.get_deployment(deployment.deployment_id)
                    if self._target_url.rstrip("/") in rechecked.urls:
                        return rechecked
                except Exception:
                    pass
        return deployment

    def get_deployment(self, deployment_id: str) -> VercelDeployment:
        try:
            response = self._client.get(f"/v13/deployments/{deployment_id}", headers=self._headers,
                                        params={"teamId": self._team_id} if self._team_id else None)
        except httpx.RequestError as exc:
            raise VercelError("No se pudo reconciliar el despliegue con Vercel.") from exc
        if response.status_code >= 400:
            raise VercelError(f"Vercel no devolvió el despliegue ({response.status_code}).")
        return self._parse(response.json())

    @classmethod
    def _parse(cls, payload: dict) -> VercelDeployment:
        deployment_id = payload.get("id") or payload.get("uid")
        state = payload.get("readyState") or payload.get("state")
        url = payload.get("url")
        project_id = payload.get("projectId")
        if not isinstance(deployment_id, str) or not isinstance(state, str):
            raise VercelError("La respuesta de Vercel no identifica inequívocamente el despliegue.")
        if url:
            url = url if url.startswith("https://") else f"https://{url}"
            cls._require_https(url)
        urls = []
        for candidate in [url, *(payload.get("alias") or [])]:
            if not isinstance(candidate, str):
                continue
            candidate = candidate if candidate.startswith("https://") else f"https://{candidate}"
            cls._require_https(candidate)
            urls.append(candidate.rstrip("/"))
        return VercelDeployment(deployment_id, state.upper(), url, project_id if isinstance(project_id, str) else None, tuple(urls))

    @staticmethod
    def _require_https(value: str) -> None:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("Vercel requiere destino HTTPS absoluto.")
