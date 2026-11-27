"""Audit trail for dead-letter resend/purge actions.

The dead letters themselves live in Service Bus, never here - this table exists only
because Service Bus keeps no record of a message once it leaves the dead-letter queue
(resent or purged), and that action (who, when, under what verdict) is worth keeping.

Revision ID: 0023_dead_letter_actions
Revises: 0022_conflict_category_columns
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op

revision = "0023_dead_letter_actions"
down_revision = "0022_conflict_category_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE dead_letter_actions (
            record_id       TEXT PRIMARY KEY,
            dead_letter_id  TEXT NOT NULL,
            source          TEXT NOT NULL,
            event_type      TEXT NOT NULL,
            action          TEXT NOT NULL CHECK (action IN ('RESENT', 'PURGED')),
            performed_by    TEXT NOT NULL,
            performed_at    TIMESTAMPTZ NOT NULL,
            verdict_at_time TEXT,
            bulk            BOOLEAN NOT NULL
        );
        CREATE INDEX dead_letter_actions_performed_at_idx
            ON dead_letter_actions (performed_at DESC);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS dead_letter_actions;")
