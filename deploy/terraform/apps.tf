# Container Apps inside the VNet with an internal-only environment: the handbook app has no public
# address; it calls APIM with its managed identity.
resource "azurerm_container_app_environment" "this" {
  name                           = "cae-${local.name}"
  resource_group_name            = azurerm_resource_group.this.name
  location                       = var.location
  log_analytics_workspace_id     = azurerm_log_analytics_workspace.this.id
  infrastructure_subnet_id       = azurerm_subnet.apps.id
  internal_load_balancer_enabled = true
  zone_redundancy_enabled        = true
  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
  tags = local.tags
}

resource "azurerm_container_app" "rag" {
  name                         = "ca-${local.name}-handbook"
  resource_group_name          = azurerm_resource_group.this.name
  container_app_environment_id = azurerm_container_app_environment.this.id
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"
  tags                         = local.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app.id]
  }

  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.app.id
  }

  ingress {
    external_enabled = false # reachable inside the VNet only
    target_port      = 8041
    transport        = "http"
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    min_replicas = 1
    max_replicas = 5
    http_scale_rule {
      name                = "concurrency"
      concurrent_requests = "20"
    }
    container {
      name    = "handbook"
      image   = "${azurerm_container_registry.this.login_server}/azure-ai-platform:${var.image_tag}"
      cpu     = 0.5
      memory  = "1Gi"
      command = ["uvicorn", "platform_ai.rag:app", "--host", "0.0.0.0", "--port", "8041"]
      env {
        name  = "GATEWAY_URL"
        value = azurerm_api_management.this.gateway_url
      }
      env {
        name  = "USE_MANAGED_IDENTITY"
        value = "1"
      }
      env {
        name  = "GATEWAY_SCOPE"
        value = "api://ai-gateway-${var.environment}/.default"
      }
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.app.client_id
      }
      env {
        name  = "AZURE_SEARCH_ENDPOINT"
        value = "https://${azurerm_search_service.this.name}.search.windows.net"
      }
      env {
        name  = "AZURE_SEARCH_INDEX"
        value = "handbook"
      }
      env {
        name  = "EMBED_DIM"
        value = "3072"
      }
      env {
        name  = "APPLICATIONINSIGHTS_CONNECTION_STRING"
        value = azurerm_application_insights.this.connection_string
      }
      liveness_probe {
        transport = "HTTP"
        port      = 8041
        path      = "/health"
      }
    }
  }
}
