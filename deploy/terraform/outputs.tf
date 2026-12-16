output "gateway_url" {
  value = azurerm_api_management.this.gateway_url
}
output "gateway_scope" {
  value = "api://ai-gateway-${var.environment}/.default"
}
output "handbook_app_fqdn" {
  value = azurerm_container_app.rag.ingress[0].fqdn
}
output "acr_login_server" {
  value = azurerm_container_registry.this.login_server
}
