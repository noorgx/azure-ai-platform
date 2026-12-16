# 0003. Token budgets and cost per team

Date: 2026-12-16. Status: accepted.

## Decision
- **Limits per team** (tokens per minute, monthly tokens) live in one Terraform map, `var.teams`. The APIM policy is rendered from it, so a budget change is a reviewed pull request.
- **Counting:** a call reserves its estimated prompt tokens plus `max_tokens` (or 512 when not given), and is then settled to the real `usage`. A 2,000-token answer counts 2,000 even if 512 were reserved. Measured locally: 64 clients against a 50,000-tokens-per-minute team admitted 49,840 tokens in each of three minutes, never over.
- **Cost:**
  - Local: every call writes a usage row (team, deployment, prompt and completion tokens, cost at the configured price), and `/admin/usage` is the monthly chargeback.
  - Azure: APIM emits token metrics per team to Application Insights; a scheduled query alerts when a team passes 80% of its quota.
  - A Consumption budget on the resource group alerts at 80% forecast and 100% actual.
- **Quota reviews:** each quarter, from the chargeback report (handbook: use of AI tools).
