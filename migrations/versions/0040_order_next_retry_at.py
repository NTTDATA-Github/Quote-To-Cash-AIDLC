"""BE-28: `next_retry_at` on `orders` — when a live `RetryPolicySpec` schedule exists for
an order's erp_type, `DeliveryHandler` computes this on each transient failure and
`RetryScheduler` scans for it to redrive deliveries on their own schedule, instead of the
queue's own fixed redrive. `NULL` (every existing row, and any order with no live
schedule) means exactly that: nothing for the scheduler to pick up, unchanged.

Revision ID: 0040_order_next_retry_at
Revises: 0039_signin_invites
Create Date: 2026-12-25
"""

from __future__ import annotations

from alembic import op

revision = "0040_order_next_retry_at"
down_revision = "0039_signin_invites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE orders ADD COLUMN next_retry_at TIMESTAMPTZ;")
    # The scheduler's own scan (`state = 'RETRYING' AND next_retry_at <= now()`).
    op.execute(
        "CREATE INDEX idx_orders_next_retry_at ON orders (next_retry_at) "
        "WHERE next_retry_at IS NOT NULL;"
    )


def downgrade() -> None:
    op.execute("DROP INDEX idx_orders_next_retry_at;")
    op.execute("ALTER TABLE orders DROP COLUMN next_retry_at;")
