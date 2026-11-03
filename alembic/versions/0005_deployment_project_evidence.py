"""Persist the Vercel project selected for each deployment.

Revision ID: 0005_deployment_project_evidence
Revises: 0004_contract_compatibility
"""

from alembic import op
import sqlalchemy as sa


revision = "0005_deployment_project_evidence"
down_revision = "0004_contract_compatibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("despliegues", sa.Column("vercel_proyecto_id", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("despliegues", "vercel_proyecto_id")
