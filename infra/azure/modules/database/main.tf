# Postgres Flexible Server — replaces Aurora Serverless v2. No serverless-v2-exact
# equivalent on Azure; Burstable SKU + storage autoscale is the closest "pay for what you
# use" match (see ADR-0023).
#
# Network mode is fixed at creation (public vs. VNet-integrated) — unlike the
# `publicly_accessible`, this is not a flag you flip later without recreating the server.
# `public_access` here only controls the firewall rule, same lever semantics as the public_access flag in variables.tf.

# var.db_password is "" on every normal apply (same pattern as modules/odoo and
# modules/keycloak) - nobody should ever need to retype the real password once it's
# set. Unlike Odoo, there's no pre-existing Key Vault secret to read back here on the
# very first apply that adds this, so that one apply generates a new one via
# random_password instead; every apply after that, the unchanged state value wins.
resource "random_password" "db" {
  count   = var.db_password == "" ? 1 : 0
  length  = 24
  special = false
}

locals {
  db_password = var.db_password != "" ? var.db_password : random_password.db[0].result
}

resource "azurerm_postgresql_flexible_server" "main" {
  name                   = "${var.prefix}-pg"
  resource_group_name    = var.resource_group_name
  location               = var.location
  version                = "16"
  sku_name               = var.sku_name
  storage_mb             = var.storage_mb
  auto_grow_enabled      = true
  administrator_login    = var.db_username
  administrator_password = local.db_password
  zone                   = "1"

  lifecycle {
    ignore_changes = [administrator_password, zone]
  }
}

resource "azurerm_key_vault_secret" "db_password" {
  name         = "portal-db-password"
  key_vault_id = var.vault_id
  value        = local.db_password

  lifecycle {
    ignore_changes = [value]
  }
}

resource "azurerm_postgresql_flexible_server_database" "main" {
  name      = var.db_name
  server_id = azurerm_postgresql_flexible_server.main.id
  collation = "en_US.utf8"
  charset   = "UTF8"
}

# Debug convenience (public_access=true, see variables.tf): any IP can
# reach the server. Unsafe for real data — credentials are still required.
resource "azurerm_postgresql_flexible_server_firewall_rule" "allow_all" {
  count            = var.public_access ? 1 : 0
  name             = "allow-all"
  server_id        = azurerm_postgresql_flexible_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "255.255.255.255"
}
