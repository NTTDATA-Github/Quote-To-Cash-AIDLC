"""Add order_conflicts.source; scope the one-open-per-order uniqueness to (order_id, source).

A failed outbound delivery and an inbound reconcile divergence are different conflicts and may
both be open on one order at once (ADR-0027). So the partial unique index becomes per
(order_id, source) instead of per order. Existing rows default to DELIVERY — what they are.

Revision ID: 0026_conflict_source
Revises: 0025_conflict_resolved_by
Create Date: 2026-12-02
"""

from alembic import op

revision = "0026_conflict_source"
down_revision = "0025_conflict_resolved_by"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE order_conflicts ADD COLUMN source TEXT NOT NULL DEFAULT 'DELIVERY';
        DROP INDEX IF EXISTS order_conflicts_one_open_per_order;
        CREATE UNIQUE INDEX order_conflicts_one_open_per_order_source
            ON order_conflicts (order_id, source)
            WHERE status IN ('OPEN', 'IN_REVIEW');
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS order_conflicts_one_open_per_order_source;
        CREATE UNIQUE INDEX order_conflicts_one_open_per_order
            ON order_conflicts (order_id)
            WHERE status IN ('OPEN', 'IN_REVIEW');
        ALTER TABLE order_conflicts DROP COLUMN IF EXISTS source;
        """
    )
