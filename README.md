# Azure AI Platform: private LLM apps with a token budget per team

Showcase project (not client work). One private Azure platform that several teams build LLM apps on:
- an AI gateway with a tokens-per-minute limit and a monthly quota per team
- cost per team
- no public endpoints on models or data
- deploys through a pipeline

A sample app, a handbook assistant (RAG on AI Search), runs on it.

API Management (AI gateway policies) · Azure OpenAI (2 regions) · Azure AI Search · Container Apps · Key Vault · private endpoints · Entra ID · Terraform (azurerm 5.16, azapi) · Azure DevOps · Azure Monitor · Python (FastAPI) · React 19 + shadcn/ui

![Teams and cost](docs/screenshots/1-teams-cost.png)

## Results

Not deployed: Terraform validates, and the security scan passes; applying it needs an Azure subscription. The gateway, budgets and RAG app run locally against a stand-in for each Azure service (ADR 0001). Raw output: `artifacts/`.

**Gateway** (`scripts/load_gateway.py`, against fake OpenAI-compatible backends so the numbers are the gateway's own)

| What | Number |
|---|---|
| Added latency | **9 ms** at p50 (29.8 ms through the gateway vs 20.8 ms direct, 32 clients) |
| Throughput | 577 requests/s on 2 Python workers (8,650 calls in 15 s, all 200) |
| Budget accuracy | 64 clients against a 50,000 tokens/minute team for 3 full minutes: **49,840 tokens admitted each minute, never over**; 5,646 calls refused with 429 and Retry-After |
| Failover | primary backend answering 429 to 30% of calls: **100% of client calls succeeded**; 1,265 moved to the secondary |

**Handbook assistant** (`scripts/eval_rag.py`: 34 questions over a generated handbook whose facts are made up, so only retrieval can answer)

| What | Number |
|---|---|
| Answers with the exact fact | **34 of 34** |
| Right document among the top 4 | 34 of 34 |
| Latency, tokens | p50 1.1 s; 379 tokens per question (local qwen3.5:4b and qwen3-embedding behind the gateway) |

**Infrastructure checks**

| What | Number |
|---|---|
| `terraform validate` | passes (68 resources) |
| checkov | **112 passed, 0 failed**, 12 skipped, each with a written reason in the code (cost choices, Microsoft-managed keys, one false positive) |
| Tests | 11 pytest: budget atomicity under 50 concurrent calls, minute vs month limits, settle to real usage; live gateway tests for subscription keys, Entra tokens, a wrong audience, a team without the deployment, and 429 with Retry-After |

## How it works

1. **Auth:** a team calls the gateway with an Entra ID token for the gateway's app registration (each team is an app role) or with its product subscription key. Tokens are checked for audience, issuer and role.
2. **Budget:** before forwarding, the gateway reserves the estimated prompt tokens plus `max_tokens` against the team's minute and month counters, atomically.
   - Over the minute limit: 429 with `Retry-After`.
   - Over the monthly quota: 403.
   - After the response, the reservation is settled to the real usage.
3. **Backends:** two Azure OpenAI accounts in two regions form a pool. A 429 or 5xx trips that member's circuit breaker and the call goes to the next one. APIM calls them with its managed identity; keys are disabled on the accounts.
4. **Cost:** every call is attributed to a team.
   - Azure: APIM emits token metrics with team and deployment dimensions; a KQL alert fires at 80% of a team's quota; a resource-group budget alerts on forecast and actual spend.
   - Local: usage rows and `/admin/usage`.
5. **Private network:**
   - Azure OpenAI, AI Search, Key Vault, Storage and ACR are reachable only through private endpoints with private DNS.
   - The Container Apps environment is internal.
   - Deploys run on a self-hosted agent inside the VNet.
6. **Budgets in code:** the teams and their limits are one Terraform map; the APIM policy is rendered from it.

The APIM policy is in `apim/openai-api-policy.xml.tftpl`:
- `validate-azure-ad-token`
- `azure-openai-token-limit` per team
- `azure-openai-emit-token-metric`
- `authentication-managed-identity`
- backend pool with retry

## Screenshots

| | |
|---|---|
| ![Teams and cost](docs/screenshots/1-teams-cost.png) | ![Assistant](docs/screenshots/2-assistant.png) |

## Architecture

Nine draw.io diagrams in `docs/diagrams/architecture.drawio` (PNG next to it), with official Azure icons:

| | |
|---|---|
| ![Context](docs/diagrams/1-context.png) | ![Containers](docs/diagrams/2-containers.png) |
| ![Deployment](docs/diagrams/3-deployment-azure.png) | ![Data flow](docs/diagrams/4-data-flow.png) |
| ![Sequence](docs/diagrams/5-sequence.png) | ![Use cases](docs/diagrams/6-use-cases.png) |
| ![Modules](docs/diagrams/7-modules.png) | ![ERD](docs/diagrams/8-erd.png) |
| ![State machines](docs/diagrams/9-state-machines.png) | |

Decisions: `docs/adr/` (APIM as the AI gateway with a local stand-in, private by default, budgets and cost, RAG on AI Search).

```
apim/              APIM policy template (rendered per team by Terraform)
deploy/terraform/  network, AI services, APIM (+ azapi backend pool), Entra app roles, apps, monitoring, budget
platform_ai/       gateway (local stand-in for APIM), budgets (Redis Lua), RAG app, search backends
scripts/           corpus, eval, load test, fake backend, seed, diagrams
azure-pipelines.yml  test, checkov, image to ACR, plan and apply with approval
web/               teams, budgets and cost; assistant (React, shadcn/ui)
```

## Run it

```sh
docker compose up -d db redis entra ollama
uv sync && uv run uvicorn platform_ai.gateway:app --port 8040 &   # creates the tables
uv run python scripts/seed.py                                     # 3 teams, budgets, keys
GATEWAY_URL=http://127.0.0.1:8040 uv run uvicorn platform_ai.rag:app --port 8041 &
uv run python scripts/eval_rag.py                                 # ingest + 34 questions
uv run pytest -q                                                  # unit + live gateway tests
cd web && npm ci && npm run dev                                   # http://localhost:5194
```

## Deploy

```sh
cd deploy/terraform && terraform init -backend-config=backend.hcl
terraform apply -var alert_email=<you> -var apim_publisher_email=<you>
```

Or through `azure-pipelines.yml` with a workload-identity service connection and a self-hosted agent pool in the VNet.

Rough monthly fixed cost at list prices (check the Azure pricing calculator for your region):
- API Management Standard v2: about $700
- AI Search Standard with 2 replicas: about $500
- ACR Premium: about $50
- 6 private endpoints: about $45
- Container Apps, Log Analytics and the rest: about $100

Total about $1,400 a month, plus tokens per team (budget in `var.teams`).

## Todo (needs the owner)

- Azure subscription with Azure OpenAI access in two regions, an Entra tenant where an app registration can be created, then `terraform apply`.
- An Azure DevOps project with a workload-identity service connection and a self-hosted agent pool.
- GitHub Actions billing for the GitHub CI.

## Limits

- The APIM policy has not run in a real APIM instance yet: it is checked by Terraform's render, not executed. The local gateway implements and tests the same behaviour.
- Model names and capacities are variables; available models differ by region.
- Token estimates use `o200k_base`; the local model's tokenizer differs, and the settle step corrects that.
