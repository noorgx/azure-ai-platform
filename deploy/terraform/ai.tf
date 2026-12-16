locals {
  openai_regions = { primary = var.location, secondary = var.secondary_location }
  deployments = {
    chat  = var.chat_model
    embed = var.embedding_model
  }
  openai_deployments = { for p in setproduct(keys(local.openai_regions), keys(local.deployments)) : "${p[0]}-${p[1]}" => { account = p[0], name = p[1] } }
}

# Two Azure OpenAI accounts in two regions: the APIM backend pool spreads load and fails over.
# Keys are disabled: only Entra ID (APIM's managed identity) can call them, only over private endpoints.
resource "azurerm_cognitive_account" "openai" {
  #checkov:skip=CKV2_AZURE_22:Microsoft-managed keys; customer-managed keys need an HSM-backed vault, add when a customer requires it
  for_each                      = local.openai_regions
  name                          = "oai-${local.name}-${each.key}-${random_string.suffix.result}"
  resource_group_name           = azurerm_resource_group.this.name
  location                      = each.value
  kind                          = "OpenAI"
  sku_name                      = "S0"
  custom_subdomain_name         = "oai-${local.name}-${each.key}-${random_string.suffix.result}"
  public_network_access_enabled = false
  local_auth_enabled            = false
  # Data loss prevention: the account may call out only to the platform's own search service.
  outbound_network_access_restricted = true
  fqdns                              = ["srch-${local.name}-${random_string.suffix.result}.search.windows.net"]
  tags                               = local.tags
  network_acls {
    default_action = "Deny"
  }
  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_cognitive_deployment" "this" {
  for_each             = local.openai_deployments
  name                 = each.value.name
  cognitive_account_id = azurerm_cognitive_account.openai[each.value.account].id
  model {
    format  = "OpenAI"
    name    = local.deployments[each.value.name].name
    version = local.deployments[each.value.name].version
  }
  sku {
    name     = "GlobalStandard"
    capacity = local.deployments[each.value.name].capacity_k_tpm
  }
}

resource "azurerm_search_service" "this" {
  #checkov:skip=CKV_AZURE_208:2 replicas give the read SLA; the index is rebuilt from documents, so the write SLA (3 replicas) is not worth the cost
  name                          = "srch-${local.name}-${random_string.suffix.result}"
  resource_group_name           = azurerm_resource_group.this.name
  location                      = var.location
  sku                           = "standard"
  replica_count                 = 2 # read availability SLA
  partition_count               = 1
  public_network_access_enabled = false
  local_authentication_enabled  = false
  tags                          = local.tags
  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_storage_account" "docs" {
  #checkov:skip=CKV_AZURE_59:public access is off through public_network_access = "Disabled" (the check reads the deprecated attribute)
  #checkov:skip=CKV_AZURE_33:no queues in this account
  #checkov:skip=CKV_AZURE_206:ZRS replication; the documents are reloadable from source
  #checkov:skip=CKV2_AZURE_1:Microsoft-managed keys, as for the OpenAI accounts
  name                            = "st${replace(local.name, "-", "")}${random_string.suffix.result}"
  resource_group_name             = azurerm_resource_group.this.name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  min_tls_version                 = "TLS1_2"
  public_network_access           = "Disabled"
  shared_access_key_enabled       = false
  allow_nested_items_to_be_public = false
  tags                            = local.tags
  blob_properties {
    versioning_enabled = true
    delete_retention_policy {
      days = 30
    }
  }
}

resource "azurerm_key_vault" "this" {
  name                          = "kv-${local.name}-${random_string.suffix.result}"
  resource_group_name           = azurerm_resource_group.this.name
  location                      = var.location
  tenant_id                     = data.azurerm_client_config.current.tenant_id
  sku_name                      = "standard"
  rbac_authorization_enabled    = true
  purge_protection_enabled      = true
  soft_delete_retention_days    = 90
  public_network_access_enabled = false
  tags                          = local.tags
  network_acls {
    default_action = "Deny"
    bypass         = "AzureServices"
  }
}

resource "azurerm_container_registry" "this" {
  name                = "cr${replace(local.name, "-", "")}${random_string.suffix.result}"
  resource_group_name = azurerm_resource_group.this.name
  location            = var.location
  #checkov:skip=CKV_AZURE_165:one region runs containers; geo-replication would only add cost
  #checkov:skip=CKV_AZURE_164:image signing (Notation) is enforced in the pipeline, not with the legacy content trust
  sku                           = "Premium" # private endpoints need Premium
  admin_enabled                 = false
  public_network_access_enabled = false
  zone_redundancy_enabled       = true
  data_endpoint_enabled         = true
  quarantine_policy_enabled     = true
  retention_policy_in_days      = 7
  tags                          = local.tags
}

# ---------- identities and least-privilege roles ----------
resource "azurerm_user_assigned_identity" "app" {
  name                = "id-${local.name}-app"
  resource_group_name = azurerm_resource_group.this.name
  location            = var.location
  tags                = local.tags
}

locals {
  roles = {
    # APIM calls Azure OpenAI with its managed identity; nothing else may.
    apim-openai-primary   = { scope = azurerm_cognitive_account.openai["primary"].id, role = "Cognitive Services OpenAI User", principal = azurerm_api_management.this.identity[0].principal_id }
    apim-openai-secondary = { scope = azurerm_cognitive_account.openai["secondary"].id, role = "Cognitive Services OpenAI User", principal = azurerm_api_management.this.identity[0].principal_id }
    app-search-read       = { scope = azurerm_search_service.this.id, role = "Search Index Data Reader", principal = azurerm_user_assigned_identity.app.principal_id }
    app-search-write      = { scope = azurerm_search_service.this.id, role = "Search Index Data Contributor", principal = azurerm_user_assigned_identity.app.principal_id }
    app-search-index      = { scope = azurerm_search_service.this.id, role = "Search Service Contributor", principal = azurerm_user_assigned_identity.app.principal_id }
    app-blob-read         = { scope = azurerm_storage_account.docs.id, role = "Storage Blob Data Reader", principal = azurerm_user_assigned_identity.app.principal_id }
    app-acr-pull          = { scope = azurerm_container_registry.this.id, role = "AcrPull", principal = azurerm_user_assigned_identity.app.principal_id }
    app-kv-secrets        = { scope = azurerm_key_vault.this.id, role = "Key Vault Secrets User", principal = azurerm_user_assigned_identity.app.principal_id }
  }
}

resource "azurerm_role_assignment" "this" {
  for_each             = local.roles
  scope                = each.value.scope
  role_definition_name = each.value.role
  principal_id         = each.value.principal
}
