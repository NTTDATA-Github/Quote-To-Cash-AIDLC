"""BE-26: gives `erp_instance_overrides` the same append-only, versioned draft/live/
retired shape `erp_type_documents` (migration 0030) already had — one row per version,
identified by `(erp_instance_id, version)`, never `erp_instance_id` alone. Before this,
the table had one current-state row per instance, so saving a new override draft
overwrote whatever version — draft or the previously-approved live one — was already
there. Existing rows (all `status = 'draft'` or `'live'` under the old single-row shape)
become version 1 of their instance; no status changes, so anything already live stays
live.

Revision ID: 0036_erp_override_versions
Revises: 0035_client_reference_is_erp_native
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0036_erp_override_versions"
down_revision = "0035_client_reference_is_erp_native"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE erp_instance_overrides ADD COLUMN version INTEGER NOT NULL DEFAULT 1;
        ALTER TABLE erp_instance_overrides ALTER COLUMN version DROP DEFAULT;

        ALTER TABLE erp_instance_overrides DROP CONSTRAINT erp_instance_overrides_pkey;
        ALTER TABLE erp_instance_overrides
            ADD PRIMARY KEY (erp_instance_id, version);

        -- at most one live version per erp_instance_id, same rule as
        -- erp_type_documents_one_live
        CREATE UNIQUE INDEX erp_instance_overrides_one_live
            ON erp_instance_overrides (erp_instance_id)
            WHERE status = 'live';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS erp_instance_overrides_one_live;

        -- keep only each instance's highest version so the single-column PK can come back
        DELETE FROM erp_instance_overrides a
            USING erp_instance_overrides b
            WHERE a.erp_instance_id = b.erp_instance_id AND a.version < b.version;

        ALTER TABLE erp_instance_overrides DROP CONSTRAINT erp_instance_overrides_pkey;
        ALTER TABLE erp_instance_overrides ADD PRIMARY KEY (erp_instance_id);
        ALTER TABLE erp_instance_overrides DROP COLUMN version;
        """
    )
