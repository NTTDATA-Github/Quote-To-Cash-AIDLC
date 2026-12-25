"""Connect wizard draft persistence (BE-05): every in-progress "Connect an ERP" setup,
server-side, keyed by its own draft id — survives a reload or a new browser/session,
unlike the frontend's in-memory store it replaces. `sign_in`/`subsidiaries` are stored as
JSONB exactly as the wizard shapes them (same reasoning as `erp_instances.credentials`,
ADR-0012); the secret typed at "Save and test sign-in" never lands here, only its
`secret_ref`.

Revision ID: 0035_connection_drafts
Revises: 0034_reseller_status_email
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0035_connection_drafts"
down_revision = "0034_reseller_status_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE connection_drafts (
            draft_id       TEXT PRIMARY KEY,
            type_id        TEXT NOT NULL,
            reached_step   INTEGER NOT NULL DEFAULT 2,
            name           TEXT NOT NULL DEFAULT '',
            address        TEXT NOT NULL DEFAULT '',
            environment    TEXT,
            sign_in        JSONB NOT NULL DEFAULT '{}',
            subsidiaries   JSONB NOT NULL DEFAULT '[]',
            mapping        TEXT NOT NULL DEFAULT 'standard',
            secret_ref     TEXT,
            secret_info    JSONB
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS connection_drafts;")
