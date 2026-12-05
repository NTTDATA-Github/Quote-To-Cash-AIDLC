# Container Apps environment + api/worker apps.
# ALB/listeners/target groups/ACM — Container Apps' built-in ingress gives free TLS on
# *.azurecontainerapps.io, so there is no ALB-equivalent resource here at all.

resource "azurerm_container_app_environment" "main" {
  name                       = var.prefix
  resource_group_name        = var.resource_group_name
  location                   = var.location
  log_analytics_workspace_id = var.log_analytics_workspace_id

  # Azure adds this Consumption profile by default on every environment; declaring it
  # here just matches reality so `apply` doesn't try to remove it as drift.
  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

locals {
  # Same deterministic construction as modules/keycloak's own KC_HOSTNAME — computed
  # here (not threaded through root locals) specifically to avoid a dependency cycle:
  # module.keycloak needs module.compute.environment_id, so module.compute can't also
  # depend on module.keycloak.realm_url.
  keycloak_issuer = "https://${var.prefix}-keycloak.${azurerm_container_app_environment.main.default_domain}/realms/o2c"

  # Same reasoning, same fix, for module.agent: it also needs module.compute.environment_id,
  # so this can't be `module.agent[0].agent_service_url` without a cycle. Every app in one
  # Container App Environment shares this same default_domain regardless of external_enabled
  # (that flag only scopes who can reach it, not the DNS name) -- matches modules/agent's
  # own `name = "${var.prefix}-agent"` and internal-only ingress.
  # https, not http: modules/agent sets allow_insecure_connections = false on its
  # ingress, so the edge only accepts TLS even though it's internal-only.
  agent_service_url = "https://${var.prefix}-agent.${azurerm_container_app_environment.main.default_domain}"
}

resource "azurerm_container_app" "api" {
  name                         = "${var.prefix}-api"
  container_app_environment_id = azurerm_container_app_environment.main.id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"

  identity {
    type         = "UserAssigned"
    identity_ids = [var.api_identity_id]
  }

  secret {
    name  = "acr-password"
    value = var.registry_admin_password
  }

  # The dead-letter adapter (Query.deadLetters / resendDeadLetters / purgeDeadLetters)
  # needs real Service Bus access from the api container too, not just the worker -
  # without this, DefaultAzureCredential falls back to the api's managed identity, which
  # has no RBAC grant on the namespace (Microsoft.Authorization/roleAssignments/write
  # isn't available in this sandbox - see modules/iam's top comment), and every peek
  # fails with ServiceBusAuthorizationError. list_dead_letters() catches that per
  # subscription and logs it, so this failed completely silently - deadLetters just
  # returned [] regardless of what was actually in the queue. Confirmed the hard way:
  # publishing a real message that reached the DLQ still showed up as an empty list
  # until this was added.
  secret {
    name  = "servicebus-connection-string"
    value = var.servicebus_connection_string
  }

  registry {
    server               = var.registry_login_server
    username             = var.registry_admin_username
    password_secret_name = "acr-password"
  }

  template {
    min_replicas = var.api_min_replicas
    max_replicas = var.api_max_replicas

    container {
      name   = "api"
      image  = var.api_image
      cpu    = var.container_cpu
      memory = var.container_memory

      dynamic "env" {
        for_each = var.app_env
        content {
          name  = env.value.name
          value = env.value.value
        }
      }

      # DefaultAzureCredential (secrets/azure.py's KeyVaultSecretStore) can't tell which
      # of this container's identities to use without this — Container Apps' managed
      # identity endpoint needs the client ID to disambiguate for a user-assigned
      # identity, unlike system-assigned. Confirmed the hard way: without it,
      # DefaultAzureCredential fails with "invalid_scope" trying every other credential
      # type first.
      env {
        name  = "AZURE_MANAGED_IDENTITY_CLIENT_ID"
        value = var.api_identity_client_id
      }

      env {
        name  = "KEYCLOAK_ISSUER"
        value = local.keycloak_issuer
      }
      env {
        name  = "KEYCLOAK_CLIENT_ID"
        value = "o2c-portal"
      }
      env {
        name  = "AGENT_SERVICE_URL"
        value = local.agent_service_url
      }

      # Appended at the end, not inserted among the above - `env` is a plain ordered
      # list, so the azurerm provider diffs it by position; inserting in the middle
      # makes every later entry look "renamed" in a plan even though nothing about it
      # actually changed (same lesson as locals.tf's app_env list).
      # See the secret block above - matches the worker's own
      # AZURE_SERVICEBUS_CONNECTION_STRING wiring exactly.
      env {
        name        = "AZURE_SERVICEBUS_CONNECTION_STRING"
        secret_name = "servicebus-connection-string"
      }

      liveness_probe {
        transport = "HTTP"
        path      = "/livez"
        port      = 8000
      }

      readiness_probe {
        transport = "HTTP"
        path      = "/readyz"
        port      = 8000
      }
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8000
    transport        = "auto"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  # scripts/deploy_azure.sh rolls this image directly via `az containerapp update`,
  # bypassing Terraform entirely - var.api_image defaults to a "bootstrap" placeholder
  # when nothing overrides it, so a plain `terraform apply` with no -var would silently
  # roll the real running image back to that placeholder. Ignoring it here means
  # Terraform never touches it at all; the deploy script stays the one source of truth
  # for what's actually running.
  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }
}

resource "azurerm_container_app" "worker" {
  name                         = "${var.prefix}-worker"
  container_app_environment_id = azurerm_container_app_environment.main.id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"

  identity {
    type         = "UserAssigned"
    identity_ids = [var.worker_identity_id]
  }

  secret {
    name  = "acr-password"
    value = var.registry_admin_password
  }

  secret {
    name  = "servicebus-connection-string"
    value = var.servicebus_connection_string
  }

  registry {
    server               = var.registry_login_server
    username             = var.registry_admin_username
    password_secret_name = "acr-password"
  }

  template {
    min_replicas = var.worker_min_replicas
    max_replicas = var.worker_max_replicas

    container {
      name  = "worker"
      image = var.worker_image
      # WORKER_ROLE=all below means this one container runs 5 Service Bus consumers plus
      # the outbox relay and reconcile scheduler as separate threads, each holding its own
      # persistent AMQP connection. The api's default CPU/memory starves that under any
      # real load (Python's GIL serializes the AMQP/TLS work), causing connection timeouts
      # and reconnect storms — give the worker its own, larger allocation.
      cpu    = var.worker_cpu
      memory = var.worker_memory

      dynamic "env" {
        for_each = concat(var.app_env, [{ name = "WORKER_ROLE", value = "all" }])
        content {
          name  = env.value.name
          value = env.value.value
        }
      }

      # Not in var.app_env (api doesn't get this — it never touches Service Bus
      # directly, same scope as before). SAS connection string, not managed identity —
      # see modules/messaging's "worker" authorization rule.
      env {
        name        = "AZURE_SERVICEBUS_CONNECTION_STRING"
        secret_name = "servicebus-connection-string"
      }

      # Same reasoning as api's — worker's own identity, for Key Vault access via
      # DefaultAzureCredential.
      env {
        name  = "AZURE_MANAGED_IDENTITY_CLIENT_ID"
        value = var.worker_identity_client_id
      }

      env {
        name  = "KEYCLOAK_ISSUER"
        value = local.keycloak_issuer
      }
      env {
        name  = "KEYCLOAK_CLIENT_ID"
        value = "o2c-portal"
      }
      env {
        name  = "AGENT_SERVICE_URL"
        value = local.agent_service_url
      }
    }
  }

  # Same reasoning as the api app above - scripts/deploy_azure.sh rolls this image
  # directly, bypassing Terraform.
  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }
}
