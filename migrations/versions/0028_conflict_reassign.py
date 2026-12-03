"""Re-add order_conflicts.assigned_to (ADR-0027 step 3).

Dropped in 0024 as dead weight (always NULL). ADR-0027 gives it a real use: the operator who
claimed a conflict, which also moves it OPEN -> IN_REVIEW. Nullable — NULL means unassigned.

Revision ID: 0028_conflict_reassign
Revises: 0027_conflict_fields
Create Date: 2026-12-02
"""

from alembic import op

revision = "0028_conflict_reassign"
down_revision = "0027_conflict_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE order_conflicts ADD COLUMN assigned_to TEXT;")


def downgrade() -> None:
    op.execute("ALTER TABLE order_conflicts DROP COLUMN IF EXISTS assigned_to;")
