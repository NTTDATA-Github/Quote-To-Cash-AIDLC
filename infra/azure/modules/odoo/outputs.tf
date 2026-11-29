output "fqdn" {
  value = azurerm_container_app.odoo.ingress[0].fqdn
}

output "db_fqdn" {
  value = azurerm_postgresql_flexible_server.odoo.fqdn
}

# Exposed so other modules (keycloak) can add their own database to this same server
# instead of standing up a third Postgres server — see infra/azure/modules/keycloak.
output "db_server_id" {
  value = azurerm_postgresql_flexible_server.odoo.id
}

output "db_admin_username" {
  value = azurerm_postgresql_flexible_server.odoo.administrator_login
}

# The real current password, resolved whether or not var.odoo_db_password was
# supplied this run - modules/keycloak needs this directly (its own KC_DB_PASSWORD
# isn't protected by any ignore_changes), not the raw, possibly-empty variable.
output "resolved_db_password" {
  value     = local.odoo_db_password
  sensitive = true
}
