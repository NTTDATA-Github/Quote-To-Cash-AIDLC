locals {
  prefix = "${var.name_prefix}-${var.environment}" # "o2c-staging" — used for hyphen-safe names
  suffix = random_string.suffix.result             # for globally-unique names (storage/acr/kv)

  # Alphanumeric-only, no hyphens: Storage Account / ACR / Key Vault name rules.
  prefix_alnum = replace(local.prefix, "-", "")

  # Messaging topology — the 5 subscriptions and their filters,
  # renamed for Service Bus (no ".fifo" suffix convention; sessions give FIFO instead).
  topic_name = "platform-domain-events"

  subscription_filters = {
    "order-processing"  = ["OrderSubmitted", "OrderAmended"]
    "order-delivery"    = ["OrderReadyForDelivery", "OrderCancellationRequested"]
    "order-fulfillment" = ["ShipmentRecorded", "InvoiceRecorded"]
    "projections"       = null
    "webhook-dispatch" = [
      "OrderSentToErp", "OrderConfirmed", "OrderClosed", "OrderRejected",
      "OrderRetrying", "OrderCancelled", "ShipmentRecorded", "InvoiceRecorded",
    ]
  }

  max_delivery_count = 5

  # Shared container environment for both the api and worker apps.
  app_env = [
    { name = "APP_PROFILE", value = "postgres" },
    { name = "DATABASE_URL", value = module.database.database_url },
    { name = "CLOUD_PROVIDER", value = "azure" },
    { name = "AZURE_SERVICEBUS_NAMESPACE", value = module.messaging.namespace_fqdn },
    # Matches settings.py's AZURE_SERVICEBUS_TOPIC exactly - was DOMAIN_TOPIC_NAME,
    # which nothing in the app ever read (settings.py always fell back to its own
    # hardcoded default instead, which happened to equal the real topic name - worked
    # by coincidence, not because this was actually wired up).
    { name = "AZURE_SERVICEBUS_TOPIC", value = module.messaging.topic_name },
    { name = "AZURE_KEY_VAULT_URI", value = module.secrets.vault_uri },
    { name = "ERP_ADAPTER_MODE", value = var.erp_adapter_mode },
    { name = "RECONCILE_INTERVAL_SECONDS", value = tostring(var.reconcile_interval_seconds) },
    { name = "LOG_LEVEL", value = "INFO" },
    { name = "ENTRA_TENANT_ID", value = var.entra_tenant_id },
    # Ternary, not coalesce(): coalesce() also rejects "" as a non-match, so it errors
    # with nothing left to return when client_id is null. module.identity.client_id is
    # null when var.create_entra_app=false, and Container Apps' env value must be a real
    # string. Empty string is exactly what makes composition._resolve_identity_provider
    # fall back to the header stub, same as an unset KEYCLOAK_ISSUER.
    { name = "ENTRA_CLIENT_ID", value = module.identity.client_id != null ? module.identity.client_id : "" },
    { name = "CORS_ALLOWED_ORIGINS", value = var.cors_allowed_origins },
    # Mapping service LLM: OpenAI-format model on Azure Foundry. The model id is the
    # Terraform-created deployment name, so the app can't drift from what is deployed.
    { name = "FOUNDRY_ENDPOINT", value = module.foundry.foundry_endpoint },
    { name = "MAPPING_LLM_PROVIDER", value = "openai" },
    { name = "MAPPING_OPENAI_MODEL", value = module.foundry.deployment_name },
    # Both appended at the end, not inserted among the above - `env` is a plain ordered
    # list (not a map), so the azurerm provider diffs it by position; inserting in the
    # middle makes every later entry look "renamed" in a plan even though nothing about
    # it actually changed. Appending keeps the diff isolated to just these two adds.
    #
    # The worker's ServiceBusConsumerRunner uses this to dead-letter explicitly, with
    # the real exception as the reason, on a message's last allowed attempt - must
    # match max_delivery_count above exactly (see settings.py).
    { name = "AZURE_SERVICEBUS_MAX_DELIVERY_COUNT", value = tostring(local.max_delivery_count) },
    # Dead-letter viewer's Azure Monitor correlation chart (IntegrationHealth port) -
    # the workspace GUID, not its ARM resource id (see modules/observability/outputs.tf).
    # Querying it also needs the one-time "Log Analytics Reader" grant documented in
    # docs/deploy-azure.md's bootstrap section - this env var alone isn't enough.
    { name = "AZURE_LOG_ANALYTICS_WORKSPACE_ID", value = module.observability.workspace_guid },
  ]
}
