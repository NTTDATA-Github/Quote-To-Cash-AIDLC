"""Add order_conflicts.resolved_by.

Who manually resolved or dismissed a conflict (ConflictService.resolve) - None for both
an open conflict and one closed by the automatic retry-succeeded path, which is the
system acting, not a person, so there's nobody to name. Unlike the dead-letter module's
bulk resend/purge, a single-row action doesn't need a separate audit-history table - one
column on the row it's about is proportionate.

Revision ID: 0025_conflict_resolved_by
Revises: 0024_drop_conflict_assigned_to
Create Date: 2026-11-29
"""

from __future__ import annotations

from alembic import op

revision = "0025_conflict_resolved_by"
down_revision = "0024_drop_conflict_assigned_to"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE order_conflicts ADD COLUMN resolved_by TEXT;")


def downgrade() -> None:
    op.execute("ALTER TABLE order_conflicts DROP COLUMN IF EXISTS resolved_by;")
