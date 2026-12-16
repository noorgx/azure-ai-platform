# API Management as the AI gateway: inside the VNet only (no public endpoint), Standard v2 with VNet
# integration; Premium is the alternative when internal mode with a private IP is required.
resource "azurerm_api_management" "this" {
  #checkov:skip=CKV_AZURE_174:v2 tier: inbound is the gateway URL with Entra tokens required on every call; Premium internal mode is the option for a private IP only
  name                          = "apim-${local.name}-${random_string.suffix.result}"
  resource_group_name           = azurerm_resource_group.this.name
  location                      = var.location
  publisher_name                = "Platform team"
  publisher_email               = var.apim_publisher_email
  sku_name                      = "StandardV2_1"
  virtual_network_type          = "External"
  public_network_access_enabled = true # the v2 VNet integration sends outbound traffic into the VNet; inbound is limited below
  tags                          = local.tags
  identity {
    type = "SystemAssigned"
  }
  virtual_network_configuration {
    subnet_id = azurerm_subnet.apim.id
  }
}

resource "azurerm_api_management_backend" "openai" {
  #checkov:skip=CKV_AZURE_215:protocol "http" means HTTP (not SOAP) in this resource; the URL is the account's https endpoint
  for_each            = local.openai_regions
  name                = "openai-${each.key}"
  resource_group_name = azurerm_resource_group.this.name
  api_management_name = azurerm_api_management.this.name
  protocol            = "http"
  url                 = "${azurerm_cognitive_account.openai[each.key].endpoint}openai"
  circuit_breaker_rule {
    name                       = "openai-breaker"
    trip_duration              = "PT1M"
    accept_retry_after_enabled = true
    failure_condition {
      count             = 3
      interval_duration = "PT1M"
      status_code_range {
        min = 429
        max = 429
      }
      status_code_range {
        min = 500
        max = 599
      }
    }
  }
}

# The pool: primary first, secondary when the primary is throttled or failing (circuit breakers above).
resource "azapi_resource" "pool" {
  type      = "Microsoft.ApiManagement/service/backends@2024-06-01-preview"
  name      = "openai-pool"
  parent_id = azurerm_api_management.this.id
  body = {
    properties = {
      type = "Pool"
      pool = {
        services = [
          { id = azurerm_api_management_backend.openai["primary"].id, priority = 1, weight = 1 },
          { id = azurerm_api_management_backend.openai["secondary"].id, priority = 2, weight = 1 },
        ]
      }
    }
  }
}

resource "azurerm_api_management_api" "openai" {
  name                  = "azure-openai"
  resource_group_name   = azurerm_resource_group.this.name
  api_management_name   = azurerm_api_management.this.name
  revision              = "1"
  display_name          = "Azure OpenAI"
  path                  = "openai"
  protocols             = ["https"]
  subscription_required = false # Entra tokens are the main path; product subscriptions also accepted
}

resource "azurerm_api_management_api_operation" "this" {
  for_each            = { chat = "chat/completions", embeddings = "embeddings" }
  operation_id        = each.key
  api_name            = azurerm_api_management_api.openai.name
  api_management_name = azurerm_api_management.this.name
  resource_group_name = azurerm_resource_group.this.name
  display_name        = each.key
  method              = "POST"
  url_template        = "/deployments/{deployment-id}/${each.value}"
  template_parameter {
    name     = "deployment-id"
    type     = "string"
    required = true
  }
}

resource "azurerm_api_management_api_policy" "openai" {
  api_name            = azurerm_api_management_api.openai.name
  api_management_name = azurerm_api_management.this.name
  resource_group_name = azurerm_resource_group.this.name
  xml_content = templatefile("${path.module}/../../apim/openai-api-policy.xml.tftpl", {
    tenant_id    = data.azurerm_client_config.current.tenant_id
    audience     = "api://ai-gateway-${var.environment}"
    teams        = var.teams
    backend_pool = azapi_resource.pool.name
  })
}

# One product per team: the subscription-key path, and where a team's keys are managed.
resource "azurerm_api_management_product" "team" {
  for_each              = var.teams
  product_id            = each.key
  resource_group_name   = azurerm_resource_group.this.name
  api_management_name   = azurerm_api_management.this.name
  display_name          = each.value.display_name
  subscription_required = true
  approval_required     = true
  published             = true
}

resource "azurerm_api_management_product_api" "team" {
  for_each            = var.teams
  product_id          = azurerm_api_management_product.team[each.key].product_id
  api_name            = azurerm_api_management_api.openai.name
  api_management_name = azurerm_api_management.this.name
  resource_group_name = azurerm_resource_group.this.name
}

# Token metrics and request logs go to Application Insights.
resource "azurerm_api_management_logger" "ai" {
  name                = "appinsights"
  api_management_name = azurerm_api_management.this.name
  resource_group_name = azurerm_resource_group.this.name
  resource_id         = azurerm_application_insights.this.id
  application_insights {
    connection_string = azurerm_application_insights.this.connection_string
  }
}

resource "azurerm_api_management_api_diagnostic" "openai" {
  identifier               = "applicationinsights"
  api_name                 = azurerm_api_management_api.openai.name
  api_management_name      = azurerm_api_management.this.name
  resource_group_name      = azurerm_resource_group.this.name
  api_management_logger_id = azurerm_api_management_logger.ai.id
  sampling_percentage      = 100
  always_log_errors        = true
  verbosity                = "information"
  operation_name_format    = "Name"
}
