"""Add order_conflicts.conflicting_fields (the two-sided value diff, ADR-0027 step 2).

Holds [{"field", "platform", "erp"}] for a value-mismatch conflict — the data behind the
Conflict Queue's "Conflicting Fields" column. Empty for every other conflict kind.

Revision ID: 0027_conflict_fields
Revises: 0026_conflict_source
Create Date: 2026-12-02
"""

from alembic import op

revision = "0027_conflict_fields"
down_revision = "0026_conflict_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE order_conflicts "
        "ADD COLUMN conflicting_fields JSONB NOT NULL DEFAULT '[]'::jsonb;"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE order_conflicts DROP COLUMN IF EXISTS conflicting_fields;")
