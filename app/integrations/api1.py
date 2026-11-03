import hashlib
import ipaddress
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

import httpx
import rfc8785


class Api1Error(RuntimeError):
    pass


def validate_api1_base_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme == "https" and parsed.hostname:
        return base_url.rstrip("/")
    if parsed.scheme == "http" and parsed.hostname:
        try:
            is_loopback = ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            is_loopback = parsed.hostname.casefold() == "localhost"
        if is_loopback:
            return base_url.rstrip("/")
    raise ValueError("API 1 debe usar HTTPS, excepto destinos locales loopback autorizados.")


class Api1Client:
    """Authenticated API 1 client. Service credentials never leave this process."""

    def __init__(self, base_url: str, token: str, http_client: httpx.Client | None = None):
        if not base_url or not token:
            raise ValueError("API2_API1_BASE_URL y API2_API1_SERVICE_TOKEN son obligatorios para el worker.")
        validated_base_url = validate_api1_base_url(base_url)
        self._client = http_client or httpx.Client(base_url=validated_base_url, timeout=20.0, trust_env=False)
        self._headers = {"Authorization": f"Bearer {token}"}

    def export_snapshot(self, sitio_id: UUID, revision_sitio: int) -> dict[str, Any]:
        response = self._client.get(
            f"/sitios/{sitio_id}/revisiones/{revision_sitio}/exportacion", headers=self._headers
        )
        self._raise(response)
        payload = response.json()
        if set(payload) != {"snapshot_publico", "checksum_snapshot"}:
            raise Api1Error("La exportación de API 1 no cumple el contrato de snapshot.")
        canonical = rfc8785.dumps(payload["snapshot_publico"])
        checksum = hashlib.sha256(canonical).hexdigest()
        if payload["checksum_snapshot"] != checksum:
            raise Api1Error("El checksum del snapshot no coincide con RFC 8785/SHA-256.")
        return payload

    def report_generation(self, solicitud_id: UUID, payload: dict[str, Any]) -> None:
        response = self._client.post(f"/interno/construcciones/{solicitud_id}/resultado", headers=self._headers, json=payload)
        self._raise(response)

    def deployment_authorization(self, orden_id: UUID) -> dict[str, Any]:
        response = self._client.get(f"/interno/despliegues/{orden_id}/autorizacion", headers=self._headers)
        self._raise(response)
        payload = response.json()
        required = {"orden_id", "sitio_id", "revision_sitio", "artefacto_id", "autorizado"}
        if set(payload) != required or payload["autorizado"] is not True:
            raise Api1Error("La autorización de despliegue no es vigente o no cumple el contrato.")
        return payload

    def report_deployment(self, orden_id: UUID, payload: dict[str, Any]) -> None:
        response = self._client.post(f"/interno/despliegues/{orden_id}/resultado", headers=self._headers, json=payload)
        self._raise(response)

    @staticmethod
    def _raise(response: httpx.Response) -> None:
        if response.status_code >= 400:
            raise Api1Error(f"API 1 respondió {response.status_code}.")
