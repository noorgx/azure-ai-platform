# The gateway's identity in Entra ID: callers get a token for this app; each team is an app role,
# so the token's "roles" claim names the team (read by the APIM policy).
resource "random_uuid" "team_role" {
  for_each = var.teams
}

resource "azuread_application" "gateway" {
  display_name    = "ai-gateway-${var.environment}"
  identifier_uris = ["api://ai-gateway-${var.environment}"]
  owners          = [data.azurerm_client_config.current.object_id]

  dynamic "app_role" {
    for_each = var.teams
    content {
      allowed_member_types = ["Application", "User"]
      description          = "Members of team ${app_role.value.display_name} may call the AI gateway"
      display_name         = app_role.value.display_name
      id                   = random_uuid.team_role[app_role.key].result
      value                = app_role.key
      enabled              = true
    }
  }
}

resource "azuread_service_principal" "gateway" {
  client_id                    = azuread_application.gateway.client_id
  app_role_assignment_required = true # only identities given a team role get a token
}

# The handbook app's managed identity is a member of the "handbook" team.
resource "azuread_app_role_assignment" "handbook_app" {
  app_role_id         = random_uuid.team_role["handbook"].result
  principal_object_id = azurerm_user_assigned_identity.app.principal_id
  resource_object_id  = azuread_service_principal.gateway.object_id
}
