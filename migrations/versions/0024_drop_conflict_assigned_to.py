"""Drop order_conflicts.assigned_to.

Dead weight: always written as NULL (ConflictService.record_failure never set it to
anything else), never exposed in GraphQL, never shown in the UI. There's also no
operator-directory in this app to assign a conflict *to* - unlike `performed_by` on
dead-letter actions, which comes free from the authenticated principal, "assign to
someone" would need a whole user-picker feature this app doesn't have. Cut rather than
half-finished.

Revision ID: 0024_drop_conflict_assigned_to
Revises: 0023_dead_letter_actions
Create Date: 2026-11-29
"""

from __future__ import annotations

from alembic import op

revision = "0024_drop_conflict_assigned_to"
down_revision = "0023_dead_letter_actions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE order_conflicts DROP COLUMN IF EXISTS assigned_to;")


def downgrade() -> None:
    op.execute("ALTER TABLE order_conflicts ADD COLUMN assigned_to TEXT;")
