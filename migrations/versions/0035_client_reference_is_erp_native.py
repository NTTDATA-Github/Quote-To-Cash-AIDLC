"""Add orders.client_reference_is_erp_native.

True when client_reference is not the reseller's real PO number but the ERP's own
order id/number, used as a stand-in because no reseller reference exists — set only by
OrderObserved (an order adopted straight from the ERP), never by OrderSubmitted. BE-04.

Revision ID: 0035_client_reference_is_erp_native
Revises: 0034_reseller_status_email
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0035_client_reference_is_erp_native"
down_revision = "0034_reseller_status_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE orders ADD COLUMN client_reference_is_erp_native "
        "BOOLEAN NOT NULL DEFAULT false;"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS client_reference_is_erp_native;")
