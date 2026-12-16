# 0001. API Management as the AI gateway, with a local stand-in

Date: 2026-12-16. Status: accepted.

## Context
Several teams share Azure OpenAI. Each needs its own token limit and monthly quota, cost per team, and one place where auth, logging and failover are done. No team may call Azure OpenAI directly.

## Decision
- **Production:** API Management in front of a pool of two Azure OpenAI accounts in two regions.
  - Policy (`apim/openai-api-policy.xml.tftpl`, rendered by Terraform from `var.teams`): `validate-azure-ad-token`, then `azure-openai-token-limit` per team (tokens per minute plus a monthly quota, prompt tokens estimated before the call), `azure-openai-emit-token-metric` with team and deployment dimensions, and the managed identity to the backends.
  - A circuit breaker per backend plus a retry on 429 and 5xx.
  - Azure OpenAI has keys disabled and no public network access: only APIM's identity can call it.
- **Local and CI:** API Management does not run outside Azure, so `platform_ai/gateway.py` implements the same contract:
  - the same URL shape, team from token or key, 429 with `Retry-After`, 403 on quota, a priority backend pool
  - an atomic Lua check-and-reserve in Redis, so concurrent calls cannot pass a budget together
  - tested and load-tested (`artifacts/load_gateway.json`)
- **The app code is the same in both:** the `AzureOpenAI` client with deployment names; only the endpoint and the credential change.

## Rejected
- A team-run proxy in production: APIM's token policies, metrics and Entra integration are managed and supported; a custom proxy is code to patch forever.
- One Azure OpenAI deployment per team: quota per deployment is coarse, and cost moves into many places.
