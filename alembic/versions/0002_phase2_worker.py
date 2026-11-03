"""Add generation leases and immutable artifact provenance.

Revision ID: 0002_phase2_worker
Revises: 0001_api2_phase1
Create Date: 2026-10-24
"""

from alembic import op
import sqlalchemy as sa


revision = "0002_phase2_worker"
down_revision = "0001_api2_phase1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("generaciones", sa.Column("reclamante_id", sa.String(255), nullable=True))
    op.add_column("generaciones", sa.Column("reclamada_hasta", sa.DateTime(timezone=True), nullable=True))
    op.add_column("generaciones", sa.Column("fencing_token", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("generaciones", sa.Column("callback_confirmado", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("artefactos", sa.Column("sitio_id", sa.Uuid(), nullable=True))
    op.add_column("artefactos", sa.Column("revision_sitio", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE artefactos a SET sitio_id = g.sitio_id, revision_sitio = g.revision_sitio "
        "FROM generaciones g WHERE g.artefacto_id = a.artefacto_id"
    )
    op.alter_column("artefactos", "sitio_id", nullable=False)
    op.alter_column("artefactos", "revision_sitio", nullable=False)
    op.create_index("ix_artefactos_sitio_id", "artefactos", ["sitio_id"])


def downgrade() -> None:
    op.drop_index("ix_artefactos_sitio_id", table_name="artefactos")
    op.drop_column("artefactos", "revision_sitio")
    op.drop_column("artefactos", "sitio_id")
    op.drop_column("generaciones", "fencing_token")
    op.drop_column("generaciones", "callback_confirmado")
    op.drop_column("generaciones", "reclamada_hasta")
    op.drop_column("generaciones", "reclamante_id")
