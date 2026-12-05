"""Business-name rename: "ERP connection" -> "ERP instance" everywhere (code, GraphQL, UI);
this migration catches up the schema. Pre-launch (stealth mode) - no external consumers,
so a plain rename, not an additive/backward-compatible one. Metadata-only renames
(RENAME TO / RENAME COLUMN), no data rewrite.

Revision ID: 0029_rename_connection_to_instance
Revises: 0028_conflict_reassign
Create Date: 2026-12-05
"""

from alembic import op

revision = "0029_rename_connection_to_instance"
down_revision = "0028_conflict_reassign"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE erp_connections RENAME TO erp_instances;
        ALTER TABLE erp_instances RENAME COLUMN connection_id TO erp_instance_id;
        ALTER TABLE erp_instances RENAME COLUMN instance_label TO label;

        ALTER TABLE tenant_connection_bindings RENAME TO tenant_erp_instance_bindings;
        ALTER TABLE tenant_erp_instance_bindings RENAME COLUMN connection_id TO erp_instance_id;
        ALTER INDEX tenant_connection_bindings_active_pair
            RENAME TO tenant_erp_instance_bindings_active_pair;
        ALTER INDEX tenant_connection_bindings_active_customer
            RENAME TO tenant_erp_instance_bindings_active_customer;

        ALTER TABLE orders RENAME COLUMN owning_connection_id TO owning_erp_instance_id;
        ALTER TABLE quotes RENAME COLUMN routed_to_connection_id TO routed_to_erp_instance_id;

        ALTER TABLE subsidiary_routes RENAME COLUMN connection_id TO erp_instance_id;
        ALTER INDEX subsidiary_routes_connection_company_uq
            RENAME TO subsidiary_routes_erp_instance_company_uq;
        ALTER INDEX subsidiary_routes_connection_uq
            RENAME TO subsidiary_routes_erp_instance_uq;

        ALTER TABLE mapping_jobs RENAME COLUMN connection_id TO erp_instance_id;
        ALTER TABLE erp_event_inbox RENAME COLUMN connection_id TO erp_instance_id;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE erp_event_inbox RENAME COLUMN erp_instance_id TO connection_id;
        ALTER TABLE mapping_jobs RENAME COLUMN erp_instance_id TO connection_id;

        ALTER INDEX subsidiary_routes_erp_instance_uq
            RENAME TO subsidiary_routes_connection_uq;
        ALTER INDEX subsidiary_routes_erp_instance_company_uq
            RENAME TO subsidiary_routes_connection_company_uq;
        ALTER TABLE subsidiary_routes RENAME COLUMN erp_instance_id TO connection_id;

        ALTER TABLE quotes RENAME COLUMN routed_to_erp_instance_id TO routed_to_connection_id;
        ALTER TABLE orders RENAME COLUMN owning_erp_instance_id TO owning_connection_id;

        ALTER INDEX tenant_erp_instance_bindings_active_customer
            RENAME TO tenant_connection_bindings_active_customer;
        ALTER INDEX tenant_erp_instance_bindings_active_pair
            RENAME TO tenant_connection_bindings_active_pair;
        ALTER TABLE tenant_erp_instance_bindings RENAME COLUMN erp_instance_id TO connection_id;
        ALTER TABLE tenant_erp_instance_bindings RENAME TO tenant_connection_bindings;

        ALTER TABLE erp_instances RENAME COLUMN label TO instance_label;
        ALTER TABLE erp_instances RENAME COLUMN erp_instance_id TO connection_id;
        ALTER TABLE erp_instances RENAME TO erp_connections;
        """
    )
