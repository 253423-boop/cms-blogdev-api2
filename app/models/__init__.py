import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Timestamped:
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Generacion(Timestamped, Base):
    __tablename__ = "generaciones"
    __table_args__ = (CheckConstraint("revision_sitio >= 0", name="ck_generaciones_revision_no_negativa"),)

    solicitud_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    sitio_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    revision_sitio: Mapped[int] = mapped_column(Integer, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    artefacto_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checksum_artefacto: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ultimo_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    detalle_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    huella_peticion: Mapped[str] = mapped_column(String(64), nullable=False)
    reclamante_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reclamada_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fencing_token: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    callback_confirmado: Mapped[bool] = mapped_column(nullable=False, default=False)


class Artefacto(Base):
    __tablename__ = "artefactos"

    artefacto_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    checksum_artefacto: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    ruta_relativa: Mapped[str] = mapped_column(String(1024), nullable=False)
    tipo_contenido: Mapped[str] = mapped_column(String(255), nullable=False)
    sitio_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    revision_sitio: Mapped[int] = mapped_column(Integer, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Despliegue(Timestamped, Base):
    __tablename__ = "despliegues"
    __table_args__ = (CheckConstraint("revision_sitio >= 0", name="ck_despliegues_revision_no_negativa"),)

    orden_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    solicitud_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("generaciones.solicitud_id"), index=True, nullable=False)
    sitio_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    revision_sitio: Mapped[int] = mapped_column(Integer, nullable=False)
    artefacto_id: Mapped[str] = mapped_column(String(255), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    despliegue_externo_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vercel_proyecto_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    estado_vercel: Mapped[str | None] = mapped_column(String(20), nullable=True)
    destino_activado: Mapped[str | None] = mapped_column(Text, nullable=True)
    ultimo_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    detalle_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    huella_peticion: Mapped[str] = mapped_column(String(64), nullable=False)
    reclamante_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reclamada_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fencing_token: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    callback_confirmado: Mapped[bool] = mapped_column(nullable=False, default=False)
