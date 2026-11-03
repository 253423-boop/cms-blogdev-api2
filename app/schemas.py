import uuid
from enum import StrEnum
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


MAX_ARTIFACT_ID_LENGTH = 255
MAX_API1_ERROR_LENGTH = 1000


def validate_artifact_id(value: str) -> str:
    if not value or len(value) > MAX_ARTIFACT_ID_LENGTH:
        raise ValueError("artefacto_id debe tener entre 1 y 255 caracteres.")
    if "\x00" in value or "/" in value or "\\" in value or value in {".", ".."}:
        raise ValueError("artefacto_id contiene caracteres inseguros.")
    return value


def normalize_callback_error(value: str | None) -> str | None:
    return value[:MAX_API1_ERROR_LENGTH] if value is not None else None


def validate_https_destination(value: str | None) -> str | None:
    if value is None:
        return None
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("destino_activado debe ser una URL HTTPS absoluta.")
    return value


class EstadoConstruccion(StrEnum):
    PENDIENTE = "PENDIENTE"
    EN_PROCESO = "EN_PROCESO"
    GENERADA = "GENERADA"
    FALLIDA = "FALLIDA"


class EstadoDespliegue(StrEnum):
    PENDIENTE = "PENDIENTE"
    EN_PROCESO = "EN_PROCESO"
    DESPLEGADA = "DESPLEGADA"
    FALLIDA = "FALLIDA"


class GeneracionEntrada(BaseModel):
    solicitud_id: uuid.UUID
    sitio_id: uuid.UUID
    revision_sitio: int = Field(ge=0)


class GeneracionSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    solicitud_id: uuid.UUID
    sitio_id: uuid.UUID
    revision_sitio: int
    estado: EstadoConstruccion
    artefacto_id: str | None = None
    checksum_artefacto: str | None = None
    ultimo_error: str | None = Field(default=None, max_length=MAX_API1_ERROR_LENGTH)

    @field_validator("artefacto_id")
    @classmethod
    def artifact_id_is_safe(cls, value: str | None) -> str | None:
        return validate_artifact_id(value) if value is not None else None


class DespliegueEntrada(BaseModel):
    orden_id: uuid.UUID
    solicitud_id: uuid.UUID
    sitio_id: uuid.UUID
    revision_sitio: int = Field(ge=0)
    artefacto_id: str

    @field_validator("artefacto_id")
    @classmethod
    def artifact_id_is_safe(cls, value: str) -> str:
        return validate_artifact_id(value)


class DespliegueSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    orden_id: uuid.UUID
    solicitud_id: uuid.UUID
    sitio_id: uuid.UUID
    revision_sitio: int
    artefacto_id: str
    estado: EstadoDespliegue
    despliegue_externo_id: str | None = None
    estado_vercel: Literal["READY"] | None = None
    destino_activado: str | None = None
    ultimo_error: str | None = Field(default=None, max_length=MAX_API1_ERROR_LENGTH)

    @field_validator("artefacto_id")
    @classmethod
    def artifact_id_is_safe(cls, value: str) -> str:
        return validate_artifact_id(value)

    @field_validator("destino_activado")
    @classmethod
    def destination_is_https(cls, value: str | None) -> str | None:
        return validate_https_destination(value)

    @model_validator(mode="after")
    def validate_terminal_fields(self) -> "DespliegueSalida":
        if self.estado == EstadoDespliegue.DESPLEGADA:
            if not self.despliegue_externo_id or self.estado_vercel != "READY" or self.destino_activado is None:
                raise ValueError("Un despliegue exitoso requiere evidencia READY y destino activado.")
            if self.ultimo_error is not None:
                raise ValueError("ultimo_error debe ser null para un despliegue exitoso.")
        elif self.estado == EstadoDespliegue.FALLIDA:
            if self.despliegue_externo_id is not None or self.estado_vercel is not None or self.destino_activado is not None:
                raise ValueError("Un despliegue fallido no puede incluir evidencia de activacion.")
        elif self.despliegue_externo_id is not None or self.estado_vercel is not None or self.destino_activado is not None or self.ultimo_error is not None:
            raise ValueError("Un despliegue no terminal no puede incluir resultado terminal.")
        return self


class ResultadoConstruccionApi1(BaseModel):
    """Contrato de callback ResultadoConstruccionRequest de API 1."""

    model_config = ConfigDict(extra="forbid")

    sitio_id: uuid.UUID
    revision_sitio: int = Field(ge=0, strict=True)
    estado: Literal["GENERADA", "FALLIDA"]
    artefacto_id: str | None = None
    checksum_artefacto: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    ultimo_error: str | None = Field(default=None, max_length=MAX_API1_ERROR_LENGTH)

    @field_validator("artefacto_id")
    @classmethod
    def artifact_id_is_safe(cls, value: str | None) -> str | None:
        return validate_artifact_id(value) if value is not None else None

    @model_validator(mode="after")
    def validate_result_fields(self) -> "ResultadoConstruccionApi1":
        if self.estado == "GENERADA":
            if not self.artefacto_id or self.checksum_artefacto is None or self.ultimo_error is not None:
                raise ValueError("Una construccion generada requiere artefacto y checksum, sin error.")
        elif self.artefacto_id is not None or self.checksum_artefacto is not None:
            raise ValueError("Una construccion fallida no puede incluir datos de artefacto.")
        return self


class ResultadoDespliegueApi1(BaseModel):
    """Contrato de callback ResultadoDespliegueRequest de API 1."""

    model_config = ConfigDict(extra="forbid")

    solicitud_id: uuid.UUID
    sitio_id: uuid.UUID
    revision_sitio: int = Field(ge=0, strict=True)
    artefacto_id: str
    estado: Literal["DESPLEGADA", "FALLIDA"]
    despliegue_externo_id: str | None = None
    estado_vercel: Literal["READY"] | None = None
    destino_activado: str | None = None
    ultimo_error: str | None = Field(default=None, max_length=MAX_API1_ERROR_LENGTH)

    @field_validator("artefacto_id")
    @classmethod
    def artifact_id_is_safe(cls, value: str) -> str:
        return validate_artifact_id(value)

    @field_validator("destino_activado")
    @classmethod
    def destination_is_https(cls, value: str | None) -> str | None:
        return validate_https_destination(value)

    @model_validator(mode="after")
    def validate_result_fields(self) -> "ResultadoDespliegueApi1":
        if self.estado == "DESPLEGADA":
            if not self.despliegue_externo_id or self.estado_vercel != "READY" or self.destino_activado is None:
                raise ValueError("Un despliegue exitoso requiere evidencia READY y destino activado.")
            if self.ultimo_error is not None:
                raise ValueError("ultimo_error debe ser null para un despliegue exitoso.")
        elif self.despliegue_externo_id is not None or self.estado_vercel is not None or self.destino_activado is not None:
            raise ValueError("Un despliegue fallido no puede incluir evidencia de activacion.")
        return self


class SaludSalida(BaseModel):
    estado: str


class ErrorDetalle(BaseModel):
    codigo: str
    mensaje: str
    campos: dict[str, str] | None = None


class ErrorSalida(BaseModel):
    detail: ErrorDetalle
