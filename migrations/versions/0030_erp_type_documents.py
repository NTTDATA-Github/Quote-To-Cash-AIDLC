"""ERP type document (BE-08): one versioned, approvable JSON document per erp_type covering
Field Mapping, Status Rules and Error Handling together, plus a per-erp_instance override
document for the connection-level "own changes" (field mappings and status rules only —
error rules stay type-level, see ADR note in the type_document module's README/docstring).

The document body is stored as TEXT, not JSONB: JSONB reorders object keys on storage, which
would break the line-level diff the UI shows (`DocumentView.text`/`changedLines`) and the
"same text you see is the text you diff" guarantee. The content is validated JSON on write;
nothing here enforces that at the database level.

`erp_type_documents` is append-only (one row per version, never updated after insert, except
to flip `status`/`approved_*` on approval) with a partial unique index keeping at most one
'live' row per erp_type. `erp_instance_overrides` is one current-state row per erp_instance
(no version history of its own for this pass — see the ticket's reported scope cut).

Revision ID: 0030_erp_type_documents
Revises: 0029_connection_to_instance
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0030_erp_type_documents"
down_revision = "0029_connection_to_instance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE erp_type_documents (
            erp_type      TEXT NOT NULL,
            version       INTEGER NOT NULL,
            status        TEXT NOT NULL,  -- 'draft' | 'live' | 'retired'
            content_text  TEXT NOT NULL,
            created_at    TIMESTAMPTZ NOT NULL,
            created_by    TEXT NOT NULL,
            approved_at   TIMESTAMPTZ,
            approved_by   TEXT,
            PRIMARY KEY (erp_type, version)
        );

        -- at most one live version per erp_type
        CREATE UNIQUE INDEX erp_type_documents_one_live
            ON erp_type_documents (erp_type)
            WHERE status = 'live';

        CREATE TABLE erp_instance_overrides (
            erp_instance_id  TEXT PRIMARY KEY,
            erp_type         TEXT NOT NULL,
            status           TEXT NOT NULL,  -- 'draft' | 'live'
            content_text     TEXT NOT NULL,
            updated_at       TIMESTAMPTZ NOT NULL,
            updated_by       TEXT NOT NULL,
            approved_at      TIMESTAMPTZ,
            approved_by      TEXT
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS erp_instance_overrides;
        DROP INDEX IF EXISTS erp_type_documents_one_live;
        DROP TABLE IF EXISTS erp_type_documents;
        """
    )
