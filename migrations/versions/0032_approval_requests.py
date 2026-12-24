"""Approval requests (BE-01): the generic pending/approve/reject primitive behind every
"the assistant proposes, a human approves" surface — first used by an ERP type draft's
promotion to live and a subsidiary's pending connection move.

One row per request, never deleted. A newer request for the same `(kind, subject_id)`
supersedes any still-PENDING row (the application layer flips it to REJECTED before
inserting the new one), so the partial unique index below never sees two PENDING rows for
the same subject at once.

Revision ID: 0032_approval_requests
Revises: 0031_erp_instance_health_fields
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0032_approval_requests"
down_revision = "0031_erp_instance_health_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE approval_requests (
            approval_id    TEXT PRIMARY KEY,
            kind           TEXT NOT NULL,
            subject_id     TEXT NOT NULL,
            payload_text   TEXT NOT NULL,
            status         TEXT NOT NULL,  -- 'PENDING' | 'APPROVED' | 'REJECTED'
            requested_by   TEXT NOT NULL,
            requested_at   TIMESTAMPTZ NOT NULL,
            decided_by     TEXT,
            decided_at     TIMESTAMPTZ,
            note           TEXT
        );

        -- at most one PENDING request per (kind, subject_id)
        CREATE UNIQUE INDEX approval_requests_one_pending
            ON approval_requests (kind, subject_id)
            WHERE status = 'PENDING';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS approval_requests_one_pending;
        DROP TABLE IF EXISTS approval_requests;
        """
    )
