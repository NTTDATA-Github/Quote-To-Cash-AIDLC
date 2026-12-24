"""Reseller status + contact email (BE-10).

`contact_email` is a real BE-14 dependency (the quote-out/PO-in/status-out email loop
needs somewhere to send to); `status` ("active"/"paused") backs `pauseReseller`/
`resumeReseller`, the same active/paused toggle `pauseErpInstance` already has for
connections.

Revision ID: 0034_reseller_status_email
Revises: 0033_subsidiary_display_fields
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0034_reseller_status_email"
down_revision = "0033_subsidiary_display_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE resellers
            ADD COLUMN status TEXT NOT NULL DEFAULT 'active',
            ADD COLUMN contact_email TEXT;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE resellers
            DROP COLUMN status,
            DROP COLUMN contact_email;
        """
    )
