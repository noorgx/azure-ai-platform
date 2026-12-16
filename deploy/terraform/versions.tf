terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 5.16" }
    azuread = { source = "hashicorp/azuread", version = "~> 3.6" }
    random  = { source = "hashicorp/random", version = "~> 3.9" }
    # Backend pools are not in azurerm yet: created through the ARM API with azapi.
    azapi = { source = "Azure/azapi", version = "~> 2.7" }
  }
  # backend "azurerm" {} # remote state, set with -backend-config in the pipeline
}

provider "azurerm" {
  features {
    key_vault { purge_soft_delete_on_destroy = false }
    cognitive_account { purge_soft_delete_on_destroy = false }
  }
}

provider "azuread" {}

provider "azapi" {}

data "azurerm_client_config" "current" {}
