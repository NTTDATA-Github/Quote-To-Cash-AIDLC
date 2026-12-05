# Mock NetSuite + mock reseller webhook receiver (scripts/mock_netsuite.py,
# scripts/dev_webhook_receiver.py) — dev/test aids, not the shipped application. They're
# deployed as Container Apps here only so the Azure-deployed api/worker (and a human
# testing against them) have a reachable URL, the same role `scripts/local.sh` gives them
# locally. Same image (Dockerfile.mocks); CMD picks which script runs.
#
# Neither needs Key Vault or Service Bus access, or a managed identity at all — ACR
# pull is via the registry's admin credentials (modules/registry), and nothing else
# they touch needs authenticating to Azure.

resource "azurerm_container_app" "mock_netsuite" {
  name                         = "${var.prefix}-mock-netsuite"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"

  secret {
    name  = "acr-password"
    value = var.registry_admin_password
  }

  registry {
    server               = var.registry_login_server
    username             = var.registry_admin_username
    password_secret_name = "acr-password"
  }

  template {
    min_replicas = 1
    max_replicas = 1

    container {
      name   = "mock-netsuite"
      image  = var.mock_netsuite_image
      cpu    = 0.25
      memory = "0.5Gi"
      command = concat(
        [
          "python", "-m", "scripts.mock_netsuite", "--port", "8075",
          "--account-id", var.netsuite_account_id,
          "--consumer-key", var.netsuite_consumer_key,
          "--token-id", var.netsuite_token_id,
          "--consumer-secret", var.netsuite_consumer_secret,
          "--token-secret", var.netsuite_token_secret,
          "--webhook-secret", var.netsuite_webhook_secret,
        ],
        var.netsuite_erp_instance_id != "" ? [
          "--webhook-url", "https://${var.api_fqdn}/erp/webhook/${var.netsuite_erp_instance_id}"
        ] : []
      )
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8075
    transport        = "auto"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  # scripts/deploy_azure.sh rolls this image directly via `az containerapp update`
  # (same build as api/worker, bypassing Terraform) - see modules/compute's api/worker
  # resources for the full reasoning. mock_reseller below isn't touched by that script,
  # so it keeps normal Terraform-managed image handling.
  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }
}

# Mock SAP (scripts/mock_sap.py) — the OData Sales Order API stand-in, same mocks image and
# same dev/test-aid role as mock_netsuite above. Basic-auth OData read surface + a /demo
# lifecycle surface. Rolled by deploy_azure.sh, so Terraform ignores its image.
resource "azurerm_container_app" "mock_sap" {
  name                         = "${var.prefix}-mock-sap"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"

  secret {
    name  = "acr-password"
    value = var.registry_admin_password
  }

  registry {
    server               = var.registry_login_server
    username             = var.registry_admin_username
    password_secret_name = "acr-password"
  }

  template {
    min_replicas = 1
    max_replicas = 1

    container {
      name    = "mock-sap"
      image   = var.mock_netsuite_image
      cpu     = 0.25
      memory  = "0.5Gi"
      command = ["python", "-m", "scripts.mock_sap", "--port", "8076", "--username", var.sap_username, "--password", var.sap_password]
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8076
    transport        = "auto"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }
}

# ERP MCP servers (scripts/mcp_erp.py, ADR-0026) — the agent-callable front doors. One image
# (Dockerfile.mcp, which also carries the framework-free adapter source), one Container App
# per ERP, each running the generic server with its own --erp-type and pointed at that mock's
# external ingress FQDN. NetSuite signs OAuth 1.0a against the mock's real SuiteTalk surface
# (hence the same credentials/secret the mock verifies); SAP uses Basic auth over OData.
resource "azurerm_container_app" "mock_netsuite_mcp" {
  name                         = "${var.prefix}-mock-netsuite-mcp"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"

  secret {
    name  = "acr-password"
    value = var.registry_admin_password
  }

  registry {
    server               = var.registry_login_server
    username             = var.registry_admin_username
    password_secret_name = "acr-password"
  }

  template {
    min_replicas = 1
    max_replicas = 1

    container {
      name   = "mock-netsuite-mcp"
      image  = var.mcp_image
      cpu    = 0.25
      memory = "0.5Gi"
      command = concat(
        [
          "python", "-m", "scripts.mcp_erp", "--port", "8077", "--erp-type", "NETSUITE",
          "--base-url", "https://${azurerm_container_app.mock_netsuite.ingress[0].fqdn}",
          "--credentials-json", jsonencode({
            account_id   = var.netsuite_account_id,
            consumer_key = var.netsuite_consumer_key,
            token_id     = var.netsuite_token_id,
          }),
          "--secret", jsonencode({
            consumer_secret = var.netsuite_consumer_secret,
            token_secret    = var.netsuite_token_secret,
          }),
        ],
        var.mcp_auth_token != "" ? ["--auth-token", var.mcp_auth_token] : []
      )
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8077
    transport        = "auto"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }
}

resource "azurerm_container_app" "mock_sap_mcp" {
  name                         = "${var.prefix}-mock-sap-mcp"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"

  secret {
    name  = "acr-password"
    value = var.registry_admin_password
  }

  registry {
    server               = var.registry_login_server
    username             = var.registry_admin_username
    password_secret_name = "acr-password"
  }

  template {
    min_replicas = 1
    max_replicas = 1

    container {
      name   = "mock-sap-mcp"
      image  = var.mcp_image
      cpu    = 0.25
      memory = "0.5Gi"
      command = concat(
        [
          "python", "-m", "scripts.mcp_erp", "--port", "8077", "--erp-type", "SAP",
          "--base-url", "https://${azurerm_container_app.mock_sap.ingress[0].fqdn}",
          "--credentials-json", jsonencode({ username = var.sap_username }),
          "--secret", var.sap_password,
        ],
        var.mcp_auth_token != "" ? ["--auth-token", var.mcp_auth_token] : []
      )
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8077
    transport        = "auto"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }
}

resource "azurerm_container_app" "mock_reseller" {
  name                         = "${var.prefix}-mock-reseller"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"

  secret {
    name  = "acr-password"
    value = var.registry_admin_password
  }

  registry {
    server               = var.registry_login_server
    username             = var.registry_admin_username
    password_secret_name = "acr-password"
  }

  template {
    min_replicas = 1
    max_replicas = 1

    container {
      name    = "mock-reseller"
      image   = var.mock_reseller_image
      cpu     = 0.25
      memory  = "0.5Gi"
      command = ["python", "-m", "scripts.dev_webhook_receiver", "--port", "8090", "--secret", var.mock_reseller_secret]
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8090
    transport        = "auto"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
}
