"""BE-20: `requestLimit`/`polling` operational config for a connection — max concurrent
requests (configured max + a real in-use count) and the batch size/interval/backoff that
actually drives `ReconcileSweeper`'s cadence for that connection. Purely additive; every
existing row gets a safe default (`request_limit` 4, `in_use_requests` 0, `polling` '{}' —
the application layer fills in the rest of `PollingConfig`'s defaults for an empty object,
so an existing connection reads exactly the same as a newly registered one).

Revision ID: 0035_erp_instance_request_polling
Revises: 0034_reseller_status_email
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0035_erp_instance_request_polling"
down_revision = "0034_reseller_status_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE erp_instances
            ADD COLUMN request_limit INTEGER NOT NULL DEFAULT 4,
            ADD COLUMN in_use_requests INTEGER NOT NULL DEFAULT 0,
            ADD COLUMN polling JSONB NOT NULL DEFAULT '{}';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE erp_instances
            DROP COLUMN polling,
            DROP COLUMN in_use_requests,
            DROP COLUMN request_limit;
        """
    )
