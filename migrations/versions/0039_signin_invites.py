"""BE-19: `signin_invites` — a time-limited, single-use token an operator emails a
teammate to finish signing in to an in-progress ERP connection, without an operator
account. Only the token's hash is stored, never the token itself.

Revision ID: 0039_signin_invites
Revises: 0038_erp_instance_request_polling
Create Date: 2026-12-25
"""

from __future__ import annotations

from alembic import op

revision = "0039_signin_invites"
down_revision = "0038_erp_instance_request_polling"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE signin_invites (
            invite_id TEXT PRIMARY KEY,
            erp_instance_id TEXT NOT NULL,
            email TEXT NOT NULL,
            token_hash TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by TEXT NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ
        );
        CREATE INDEX ix_signin_invites_erp_instance_id ON signin_invites (erp_instance_id);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE signin_invites;")
