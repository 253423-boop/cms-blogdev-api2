"""Create API 2 intake and artifact tables.

Revision ID: 0001_api2_phase1
Revises:
Create Date: 2026-10-24
"""

from alembic import op
import sqlalchemy as sa


revision = "0001_api2_phase1"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "generaciones",
        sa.Column("solicitud_id", sa.Uuid(), primary_key=True),
        sa.Column("sitio_id", sa.Uuid(), nullable=False),
        sa.Column("revision_sitio", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("artefacto_id", sa.Uuid(), nullable=True),
        sa.Column("checksum_artefacto", sa.String(64), nullable=True),
        sa.Column("ultimo_error", sa.Text(), nullable=True),
        sa.Column("huella_peticion", sa.String(64), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision_sitio >= 0", name="ck_generaciones_revision_no_negativa"),
    )
    op.create_table(
        "artefactos",
        sa.Column("artefacto_id", sa.Uuid(), primary_key=True),
        sa.Column("checksum_artefacto", sa.String(64), nullable=False, unique=True),
        sa.Column("ruta_relativa", sa.String(1024), nullable=False),
        sa.Column("tipo_contenido", sa.String(255), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "despliegues",
        sa.Column("orden_id", sa.Uuid(), primary_key=True),
        sa.Column("solicitud_id", sa.Uuid(), sa.ForeignKey("generaciones.solicitud_id"), nullable=False),
        sa.Column("sitio_id", sa.Uuid(), nullable=False),
        sa.Column("revision_sitio", sa.Integer(), nullable=False),
        sa.Column("artefacto_id", sa.Uuid(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("despliegue_externo_id", sa.String(255), nullable=True),
        sa.Column("ultimo_error", sa.Text(), nullable=True),
        sa.Column("huella_peticion", sa.String(64), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision_sitio >= 0", name="ck_despliegues_revision_no_negativa"),
    )
    op.create_index("ix_despliegues_solicitud_id", "despliegues", ["solicitud_id"])


def downgrade() -> None:
    op.drop_index("ix_despliegues_solicitud_id", table_name="despliegues")
    op.drop_table("despliegues")
    op.drop_table("artefactos")
    op.drop_table("generaciones")
