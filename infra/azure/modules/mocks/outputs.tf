output "netsuite_fqdn" {
  value = azurerm_container_app.mock_netsuite.ingress[0].fqdn
}

output "reseller_fqdn" {
  value = azurerm_container_app.mock_reseller.ingress[0].fqdn
}

output "sap_fqdn" {
  value = azurerm_container_app.mock_sap.ingress[0].fqdn
}

output "netsuite_mcp_fqdn" {
  value = azurerm_container_app.mock_netsuite_mcp.ingress[0].fqdn
}

output "sap_mcp_fqdn" {
  value = azurerm_container_app.mock_sap_mcp.ingress[0].fqdn
}
