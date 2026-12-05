"""Tenancy module — resellers and their bindings to ERP erp_instances.

A `TenantErpInstanceBinding` links a reseller (tenant) to an ERP erp_instance plus that
reseller's customer id in that ERP, and must be verified before any inbound data is
attributed to the tenant. Uniqueness guarantees isolation:
  UNIQUE(tenant_id, erp_instance_id)  and  UNIQUE(erp_instance_id, erp_customer_id)
CRUD aggregate (not event-sourced).
"""
