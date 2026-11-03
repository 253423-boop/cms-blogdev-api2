"""Add timestamp defaults required by the ORM mappings.

Revision ID: 0006_timestamp_server_defaults
Revises: 0005_deployment_project_evidence
Create Date: 2026-10-25
"""

from alembic import op
import sqlalchemy as sa


revision = "0006_timestamp_server_defaults"
down_revision = "0005_deployment_project_evidence"
branch_labels = None
depends_on = None


_AUDITED_TIMESTAMPED_TABLES = ("generaciones", "despliegues")


def upgrade() -> None:
    for table_name in _AUDITED_TIMESTAMPED_TABLES:
        op.alter_column(
            table_name,
            "creado_en",
            existing_type=sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
        )
        op.alter_column(
            table_name,
            "actualizado_en",
            existing_type=sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
        )
    op.alter_column(
        "artefactos",
        "creado_en",
        existing_type=sa.DateTime(timezone=True),
        server_default=sa.text("CURRENT_TIMESTAMP"),
    )


def downgrade() -> None:
    op.alter_column(
        "artefactos",
        "creado_en",
        existing_type=sa.DateTime(timezone=True),
        server_default=None,
    )
    for table_name in _AUDITED_TIMESTAMPED_TABLES:
        op.alter_column(
            table_name,
            "actualizado_en",
            existing_type=sa.DateTime(timezone=True),
            server_default=None,
        )
        op.alter_column(
            table_name,
            "creado_en",
            existing_type=sa.DateTime(timezone=True),
            server_default=None,
        )
