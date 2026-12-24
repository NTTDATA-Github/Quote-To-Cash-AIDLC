"""BE-12: adds the connection-detail fields `ErpInstanceType` was missing — environment,
when it was registered, a per-connection timeout override, secret metadata (never the
secret itself) and the four named checks' last results. Purely additive; every existing row
gets a safe default (environment defaults to 'production', checks/secret_info start empty).

Revision ID: 0031_erp_instance_health_fields
Revises: 0030_erp_type_documents
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0031_erp_instance_health_fields"
down_revision = "0030_erp_type_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE erp_instances
            ADD COLUMN environment TEXT NOT NULL DEFAULT 'production',
            ADD COLUMN since TEXT,
            ADD COLUMN timeout_seconds DOUBLE PRECISION,
            ADD COLUMN secret_info JSONB,
            ADD COLUMN checks JSONB NOT NULL DEFAULT '{}';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE erp_instances
            DROP COLUMN checks,
            DROP COLUMN secret_info,
            DROP COLUMN timeout_seconds,
            DROP COLUMN since,
            DROP COLUMN environment;
        """
    )
