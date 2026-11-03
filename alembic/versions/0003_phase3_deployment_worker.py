"""Add deployment worker leases and site activation serialization.

Revision ID: 0003_phase3_deployment_worker
Revises: 0002_phase2_worker
Create Date: 2026-10-24
"""

from alembic import op
import sqlalchemy as sa


revision = "0003_phase3_deployment_worker"
down_revision = "0002_phase2_worker"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("despliegues", sa.Column("reclamante_id", sa.String(255), nullable=True))
    op.add_column("despliegues", sa.Column("reclamada_hasta", sa.DateTime(timezone=True), nullable=True))
    op.add_column("despliegues", sa.Column("fencing_token", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("despliegues", sa.Column("callback_confirmado", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("uq_despliegues_sitio_activo", "despliegues", ["sitio_id"], unique=True,
                    postgresql_where=sa.text("estado IN ('PENDIENTE', 'EN_PROCESO')"))


def downgrade() -> None:
    op.drop_index("uq_despliegues_sitio_activo", table_name="despliegues")
    op.drop_column("despliegues", "callback_confirmado")
    op.drop_column("despliegues", "fencing_token")
    op.drop_column("despliegues", "reclamada_hasta")
    op.drop_column("despliegues", "reclamante_id")
