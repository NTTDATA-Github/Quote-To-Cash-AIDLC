variable "subscription_id" {
  description = "Azure subscription id to deploy into."
  type        = string
}

variable "entra_tenant_id" {
  description = "Tenant id of the Entra External ID tenant created by hand in Phase 1 (docs/deploy-azure.md)."
  type        = string
}

variable "location" {
  description = "Azure region."
  type        = string
  default     = "eastus"
}

variable "environment" {
  description = "Environment name (used in resource names/tags). Single env for now."
  type        = string
  default     = "staging"
}

variable "name_prefix" {
  description = "Short prefix for resource names."
  type        = string
  default     = "o2c"
}

variable "resource_group_name" {
  description = "Resource group the whole stack is created in."
  type        = string
  default     = "rg-o2c-staging"
}

# This subscription's management group enforces a "Standard Tags" policy: every resource
# GROUP (not every resource) must carry these 4 tags or creation is denied — discovered by
# probing `az group create` against the real policy. See docs/deploy-azure.md.
variable "std_owner" {
  type    = string
  default = "sridar.cs@global.ntt"
}

variable "std_environment" {
  type    = string
  default = "dev"
}

variable "std_project" {
  type    = string
  default = "order-to-cash-connector"
}

variable "std_billable" {
  type    = string
  default = "No"
}

# ---------------------------------------------------------------------------
# PUBLIC ACCESS — same lever and same warning as the database module
# (see docs/deploy-azure.md and ADR-0020). true = Postgres Flexible Server allows
# 0.0.0.0-255.255.255.255 via firewall rule. Container Apps' external ingress is always
# public regardless of this flag — there is no private-ingress mode wired up here, same
# admitted gap that public_access=false has (see ADR-0020's "Revisit when").
# ---------------------------------------------------------------------------
variable "public_access" {
  description = "Allow any IP to reach Postgres directly (debug convenience; unsafe for real data)."
  type        = bool
  default     = true
}

variable "db_name" {
  description = "Portal Postgres database name."
  type        = string
  default     = "portal"
}

variable "db_username" {
  description = "Portal Postgres admin username."
  type        = string
  default     = "portal"
}

variable "db_password" {
  description = "Portal Postgres admin password. Supply via TF_VAR_db_password (never commit it)."
  type        = string
  sensitive   = true
  default     = ""
}

variable "postgres_sku_name" {
  description = "Flexible Server SKU — Burstable is the closest match to Aurora Serverless v2's \"pay for what you use\"."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "postgres_storage_mb" {
  description = "Initial storage (MB). Autoscale grows it; it never shrinks."
  type        = number
  default     = 32768
}

variable "api_image" {
  description = "Full ACR image ref for the api (repo:tag). CD sets this to the commit SHA tag."
  type        = string
  default     = ""
}

variable "worker_image" {
  description = "Full ACR image ref for the worker (repo:tag). CD sets this to the commit SHA tag."
  type        = string
  default     = ""
}

variable "api_min_replicas" {
  type    = number
  default = 1
}

variable "api_max_replicas" {
  type    = number
  default = 1
}

variable "worker_min_replicas" {
  type    = number
  default = 1
}

variable "worker_max_replicas" {
  type    = number
  default = 1
}

variable "container_cpu" {
  description = "vCPU per container (Container Apps billing unit, e.g. 0.5)."
  type        = number
  default     = 0.5
}

variable "container_memory" {
  description = "Memory per container, e.g. \"1Gi\"."
  type        = string
  default     = "1Gi"
}

variable "worker_cpu" {
  description = "vCPU for the worker container, which runs several Service Bus consumer threads at once and needs more headroom than the api's default."
  type        = number
  default     = 1.0
}

variable "worker_memory" {
  description = "Memory for the worker container, e.g. \"2Gi\"."
  type        = string
  default     = "2Gi"
}

variable "odoo_image" {
  description = "Full ACR image ref for Odoo (repo:tag). Empty uses a public placeholder until the first push (see modules/odoo)."
  type        = string
  default     = ""
}

variable "odoo_db_password" {
  description = "Password for the Odoo Postgres server. Supply via TF_VAR_odoo_db_password. Not the portal's db_password."
  type        = string
  sensitive   = true
  default     = ""
}

variable "odoo_secret_value" {
  description = "Initial Odoo connection secret JSON stored in Key Vault. Supply via TF_VAR_odoo_secret_value; empty = placeholder."
  type        = string
  sensitive   = true
  default     = ""
}

variable "erp_adapter_mode" {
  description = "ERP dispatch mode: 'real' (adapter registry) or 'stub' (StubErpAdapter for every ERP)."
  type        = string
  default     = "stub"
}

variable "reconcile_interval_seconds" {
  description = "How often the worker's ReconcileSweeper re-polls every active ERP instance (settings.py default: 900)."
  type        = number
  default     = 900
}

variable "cors_allowed_origins" {
  description = "Comma-separated UI origins allowed by the api."
  type        = string
  default     = "*"
}

variable "github_oidc_repo" {
  description = "GitHub repo (owner/name) allowed to assume the CI deploy identity via OIDC. Empty = skip creating it."
  type        = string
  default     = ""
}

variable "create_entra_app" {
  description = "Create the operator-login SPA app registration. False until the signed-in principal has Entra permission to create App Registrations (Authorization_RequestDenied otherwise). composition._resolve_identity_provider already falls back to the header stub when this is off."
  type        = bool
  default     = false
}

variable "keycloak_image" {
  description = "Full ACR image ref for Keycloak (repo:tag). Empty uses a bootstrap placeholder until the first push."
  type        = string
  default     = ""
}

variable "keycloak_admin_client_secret" {
  description = "o2c-admin-api service account secret (User Settings page's Keycloak Admin API calls). Fixed value in keycloak-realm-export.json; default here matches it."
  type        = string
  sensitive   = true
  default     = "admin-api-secret-change-me"
}

variable "keycloak_admin_password" {
  description = "Keycloak realm admin password. Empty = generate one. Supply via TF_VAR_keycloak_admin_password."
  type        = string
  sensitive   = true
  default     = ""
}

variable "mock_netsuite_image" {
  description = "Full ACR image ref for the mock NetSuite dev/test aid (repo:tag). Empty uses a bootstrap placeholder until the first push."
  type        = string
  default     = ""
}

variable "mock_reseller_image" {
  description = "Full ACR image ref for the mock reseller webhook receiver dev/test aid (repo:tag). Empty uses a bootstrap placeholder until the first push."
  type        = string
  default     = ""
}

variable "mcp_image" {
  description = "Full ACR image ref for the ERP MCP server dev/test aid (repo:tag, Dockerfile.mcp — see ADR-0026). One image serves both the NetSuite and SAP MCP Container Apps. Empty uses a bootstrap placeholder until the first push."
  type        = string
  default     = ""
}

variable "mcp_auth_token" {
  description = "Optional static bearer token for the ERP MCP servers' endpoints (ADR-0026). Empty leaves them open. Supply via TF_VAR_mcp_auth_token; a demo token, not a real credential."
  type        = string
  sensitive   = true
  default     = ""
}

variable "netsuite_erp_instance_id" {
  description = "erpInstanceId registerErpInstance returned for the NetSuite ERP instance (scripts/setup_erp_flow.py) — generated at runtime, so Terraform can't derive it. Empty skips configuring the mock's outbound webhook URL. Update this and re-apply whenever the instance is re-registered."
  type        = string
  default     = ""
}

variable "netsuite_webhook_secret" {
  description = "Must equal the value stored at that instance's webhook_secret_ref in Key Vault (modules/mocks/variables.tf default: 'ns-webhook-demo', matching mock_netsuite.py's own built-in default)."
  type        = string
  sensitive   = true
  default     = "ns-webhook-demo"
}

variable "anthropic_api_key" {
  description = "Anthropic API key for the field-mapping proposer's direct LLM adapter (replaces Bedrock — see ADR-0023). Supply via TF_VAR_anthropic_api_key; stored in Key Vault, never in state after the first apply."
  type        = string
  sensitive   = true
  default     = ""
}

# Azure Foundry (mapping-service LLM) configuration
variable "foundry_model_name" {
  description = "OpenAI-format model to deploy on Foundry (e.g., gpt-4o); also the deployment name the app calls"
  type        = string
  default     = "gpt-4o"
}

variable "foundry_model_version" {
  description = "Model version (gpt-4o: 2024-11-20)"
  type        = string
  default     = "2024-11-20"
}

variable "foundry_api_key" {
  description = "Azure Foundry API key (optional; will be rotated post-apply). Supply via TF_VAR_foundry_api_key."
  type        = string
  sensitive   = true
  default     = ""
}

# ERP agent service configuration (code generation via Claude Code CLI)
variable "agent_target_repo_url" {
  description = "Git repo URL the agent clones, modifies, and opens PRs against (e.g., https://github.com/org/repo). Supply via TF_VAR_agent_target_repo_url."
  type        = string
  sensitive   = true
  default     = ""
}

variable "agent_github_token" {
  description = "GitHub PAT for the agent (Contents + Pull Requests scopes). Supply via TF_VAR_agent_github_token."
  type        = string
  sensitive   = true
  default     = ""
}

variable "agent_anthropic_api_key" {
  description = "Anthropic API key for the agent's claude CLI (if using Anthropic, not Bedrock). Supply via TF_VAR_agent_anthropic_api_key."
  type        = string
  sensitive   = true
  default     = ""
}

variable "agent_aws_region" {
  description = "AWS region for the agent's Bedrock auth (if using Bedrock, not a direct Anthropic key). Supply via TF_VAR_agent_aws_region."
  type        = string
  default     = ""
}

variable "agent_aws_bearer_token" {
  description = "AWS Bedrock bearer token for the agent's claude CLI (CLAUDE_CODE_USE_BEDROCK=1, no Anthropic key needed). Supply via TF_VAR_agent_aws_bearer_token."
  type        = string
  sensitive   = true
  default     = ""
}

variable "coding_agent_model" {
  description = "Model the agent uses for code generation (e.g., claude-sonnet-5-5, claude-opus-5-5)"
  type        = string
  default     = "claude-sonnet-5-5"
}

variable "agent_image" {
  description = "Full ACR image ref for the agent (repo:tag). Empty uses a bootstrap placeholder until the first push."
  type        = string
  default     = ""
}
