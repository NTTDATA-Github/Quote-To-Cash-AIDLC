output "workspace_id" {
  # ARM resource id (/subscriptions/.../workspaces/<name>) — the container app
  # environment's logging destination, and the RBAC scope for the "Log Analytics
  # Reader" grant in docs/deploy-azure.md. NOT what the Monitor Query API takes.
  value = azurerm_log_analytics_workspace.main.id
}

output "workspace_guid" {
  # The workspace's own GUID (a distinct attribute from `.id` above) — what
  # azure-monitor-query's LogsQueryClient.query_workspace() actually expects. This is
  # the value AZURE_LOG_ANALYTICS_WORKSPACE_ID must carry (see locals.tf's app_env).
  value = azurerm_log_analytics_workspace.main.workspace_id
}
