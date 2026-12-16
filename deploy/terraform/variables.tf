variable "environment" {
  type    = string
  default = "prod"
}
variable "location" {
  description = "Main region (APIM, apps, search, primary Azure OpenAI)"
  type        = string
  default     = "swedencentral"
}
variable "secondary_location" {
  description = "Second Azure OpenAI account for the backend pool (failover, more quota)"
  type        = string
  default     = "francecentral"
}
variable "chat_model" {
  description = "Azure OpenAI chat model and version available in both regions"
  type        = object({ name = string, version = string, capacity_k_tpm = number })
  default     = { name = "gpt-4.1-mini", version = "2025-04-14", capacity_k_tpm = 200 }
}
variable "embedding_model" {
  type    = object({ name = string, version = string, capacity_k_tpm = number })
  default = { name = "text-embedding-3-large", version = "1", capacity_k_tpm = 350 }
}
variable "teams" {
  description = "Teams on the platform: tokens per minute and monthly token quota at the gateway"
  type        = map(object({ display_name = string, tpm = number, monthly_quota = number, monthly_budget_usd = number }))
  default = {
    handbook       = { display_name = "Handbook assistant", tpm = 60000, monthly_quota = 20000000, monthly_budget_usd = 300 }
    "data-science" = { display_name = "Data science notebooks", tpm = 30000, monthly_quota = 5000000, monthly_budget_usd = 150 }
    marketing      = { display_name = "Marketing copy", tpm = 8000, monthly_quota = 300000, monthly_budget_usd = 25 }
  }
}
variable "image_tag" {
  type    = string
  default = "latest"
}
variable "alert_email" {
  type = string
}
variable "apim_publisher_email" {
  type = string
}
