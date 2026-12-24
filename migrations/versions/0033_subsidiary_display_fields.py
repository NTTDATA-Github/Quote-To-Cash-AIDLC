"""Subsidiary display fields (BE-09): time zone, currency, and an optional location.

Genuine attributes of the subsidiary itself, not derived — unlike the admin console's
fixtures (which read "currency" off the ERP company a subsidiary routes to), nothing
else in the real backend tracks a per-company currency or a distribution-center
concept, so these live on `subsidiaries` directly. Set at creation; no mutation edits
them yet.

Revision ID: 0033_subsidiary_display_fields
Revises: 0032_approval_requests
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0033_subsidiary_display_fields"
down_revision = "0032_approval_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE subsidiaries
            ADD COLUMN time_zone TEXT NOT NULL DEFAULT '',
            ADD COLUMN currency TEXT NOT NULL DEFAULT '',
            ADD COLUMN location_id TEXT,
            ADD COLUMN location_name TEXT;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE subsidiaries
            DROP COLUMN time_zone,
            DROP COLUMN currency,
            DROP COLUMN location_id,
            DROP COLUMN location_name;
        """
    )
