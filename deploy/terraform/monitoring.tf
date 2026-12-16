resource "azurerm_log_analytics_workspace" "this" {
  name                = "log-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = var.location
  sku                 = "PerGB2018"
  retention_in_days   = 90 # prompts and answers are logged 90 days (handbook: use of AI tools)
  tags                = local.tags
}

resource "azurerm_application_insights" "this" {
  name                = "appi-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = var.location
  workspace_id        = azurerm_log_analytics_workspace.this.id
  application_type    = "web"
  tags                = local.tags
}

resource "azurerm_monitor_diagnostic_setting" "openai" {
  for_each                   = local.openai_regions
  name                       = "to-log-analytics"
  target_resource_id         = azurerm_cognitive_account.openai[each.key].id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.this.id
  enabled_log {
    category_group = "allLogs"
  }
  enabled_metric {
    category = "AllMetrics"
  }
}

resource "azurerm_monitor_action_group" "platform" {
  name                = "ag-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  short_name          = "aiplatform"
  email_receiver {
    name          = "platform-team"
    email_address = var.alert_email
  }
}

# A team close to its monthly quota: the gateway's token metric summed per team this month.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "quota" {
  name                 = "alert-${local.name}-team-quota"
  resource_group_name  = azurerm_resource_group.this.name
  location             = var.location
  scopes               = [azurerm_application_insights.this.id]
  evaluation_frequency = "PT1H"
  window_duration      = "P1D"
  severity             = 2
  criteria {
    query                   = <<-KQL
      customMetrics
      | where name == "Total Tokens" and timestamp > startofmonth(now())
      | extend team = tostring(customDimensions["team"])
      | summarize used = sum(valueSum) by team
      | join kind=inner (datatable(team: string, quota: long) [${join(", ", [for id, t in var.teams : "\"${id}\", ${t.monthly_quota}"])}]) on team
      | where used > 0.8 * quota
    KQL
    time_aggregation_method = "Count"
    operator                = "GreaterThan"
    threshold               = 0
  }
  action {
    action_groups = [azurerm_monitor_action_group.platform.id]
  }
}

# Money: one budget for the platform's resource group, alerts at 80% and 100% of the forecast.
resource "azurerm_consumption_budget_resource_group" "platform" {
  name              = "budget-${local.name}"
  resource_group_id = azurerm_resource_group.this.id
  amount            = sum([for t in var.teams : t.monthly_budget_usd]) + 1500 # team usage + fixed platform cost
  time_grain        = "Monthly"
  time_period {
    start_date = "2027-01-01T00:00:00Z"
  }
  notification {
    enabled        = true
    threshold      = 80
    operator       = "GreaterThan"
    threshold_type = "Forecasted"
    contact_groups = [azurerm_monitor_action_group.platform.id]
  }
  notification {
    enabled        = true
    threshold      = 100
    operator       = "GreaterThan"
    contact_groups = [azurerm_monitor_action_group.platform.id]
  }
}
