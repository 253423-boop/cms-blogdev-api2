"""Make artifact identifiers opaque and persist deployment callback evidence.

Revision ID: 0004_contract_compatibility
Revises: 0003_phase3_deployment_worker
Create Date: 2026-10-25
"""

from alembic import op
import sqlalchemy as sa


revision = "0004_contract_compatibility"
down_revision = "0003_phase3_deployment_worker"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "artefactos",
        "artefacto_id",
        existing_type=sa.Uuid(),
        type_=sa.String(length=255),
        postgresql_using="artefacto_id::text",
    )
    op.alter_column(
        "generaciones",
        "artefacto_id",
        existing_type=sa.Uuid(),
        type_=sa.String(length=255),
        postgresql_using="artefacto_id::text",
    )
    op.alter_column(
        "despliegues",
        "artefacto_id",
        existing_type=sa.Uuid(),
        type_=sa.String(length=255),
        postgresql_using="artefacto_id::text",
    )
    op.add_column("generaciones", sa.Column("detalle_error", sa.Text(), nullable=True))
    op.add_column("despliegues", sa.Column("estado_vercel", sa.String(length=20), nullable=True))
    op.add_column("despliegues", sa.Column("destino_activado", sa.Text(), nullable=True))
    op.add_column("despliegues", sa.Column("detalle_error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("despliegues", "detalle_error")
    op.drop_column("despliegues", "destino_activado")
    op.drop_column("despliegues", "estado_vercel")
    op.drop_column("generaciones", "detalle_error")
    op.alter_column(
        "despliegues",
        "artefacto_id",
        existing_type=sa.String(length=255),
        type_=sa.Uuid(),
        postgresql_using="artefacto_id::uuid",
    )
    op.alter_column(
        "generaciones",
        "artefacto_id",
        existing_type=sa.String(length=255),
        type_=sa.Uuid(),
        postgresql_using="artefacto_id::uuid",
    )
    op.alter_column(
        "artefactos",
        "artefacto_id",
        existing_type=sa.String(length=255),
        type_=sa.Uuid(),
        postgresql_using="artefacto_id::uuid",
    )
