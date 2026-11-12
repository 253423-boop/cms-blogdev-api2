from functools import lru_cache
from pathlib import Path
from uuid import UUID
from urllib.parse import urlparse

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="API2_", extra="ignore")

    database_url: str = Field(min_length=1)
    service_token: str = Field(min_length=32)
    artifact_storage_path: Path = Path("./var/artifacts")
    api1_base_url: str = ""
    api1_service_token: str = ""
    worker_id: str = "api2-worker"
    lease_seconds: int = Field(default=60, ge=10, le=3600)
    worker_poll_interval_seconds: int = Field(default=2, ge=1, le=3600)
    astro_command: str = "npm run build"
    astro_project_path: Path = Path("./astro")
    site_configs: dict[str, dict[str, str]] = {}
    vercel_api_base_url: str = "https://api.vercel.com"
    vercel_token: str = ""
    start_workers: bool = True

    def site_config(self, sitio_id: UUID) -> dict[str, str] | None:
        return self.site_configs.get(str(sitio_id))

    def vercel_site_config(self, sitio_id: UUID) -> dict[str, str]:
        config = self.site_config(sitio_id)
        if config is None:
            raise ValueError("No hay configuracion de sitio para el despliegue.")
        required = ("vercel_project_id", "vercel_target_url")
        if any(not config.get(key) for key in required):
            raise ValueError("El sitio no tiene configuracion Vercel completa.")
        if not self.vercel_token:
            raise ValueError("Vercel no esta configurado; no se puede activar un artefacto.")
        return config

    def validate_vercel_urls(self, target_url: str) -> None:
        for value in (self.vercel_api_base_url, target_url):
            parsed = urlparse(value)
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError("La API y el destino de Vercel deben usar URLs HTTPS absolutas.")


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_migration_database_url() -> str:
    return get_settings().database_url
