# Azure AI Platform: private LLM apps with a token budget per team

Showcase project (not client work). One private Azure platform that several teams build LLM apps on. A sample app, a handbook assistant (RAG on AI Search), runs on it.

- **AI gateway:** a tokens-per-minute limit and a monthly quota per team.
- **Cost:** attributed per team.
- **Private network:** no public endpoints on models or data.
- **Deploys:** through a pipeline.
- **Stack:** API Management (AI gateway policies), Azure OpenAI (2 regions), Azure AI Search, Container Apps, Key Vault, private endpoints, Entra ID, Terraform (azurerm 5.16, azapi), Azure DevOps, Azure Monitor, Python (FastAPI), React 19 + shadcn/ui.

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
| Latency, tokens | p50 0.7 to 1.1 s (2 runs); 379 tokens per question (local qwen3.5:4b and qwen3-embedding behind the gateway) |

**Infrastructure checks**

| What | Number |
|---|---|
| `terraform validate` | passes (68 resources) |
| checkov | **112 passed, 0 failed**, 12 skipped, each with a written reason in the code (cost choices, Microsoft-managed keys, one false positive) |
| Tests | 11 pytest: budget atomicity under 50 concurrent calls, minute vs month limits, settle to real usage; live gateway tests for subscription keys, Entra tokens, a wrong audience, a team without the deployment, and 429 with Retry-After |

## What testing found

- **The documented start command failed on Windows** (found on a fresh run, 2026-12-18): the gateway exited at startup after 30 s of pool timeouts, because psycopg's async pool cannot use uvicorn's Windows event loop. Added `scripts/serve.py`; the container image was not affected.
- **One live test failed right after the eval** (10 of 11): Ollama was swapping from the embedding model to the chat model, and the test's HTTP call used httpx's 5 s default while the gateway allows 300 s. The tests now use the gateway's timeout; 11 of 11 with the model unloaded first.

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

Code map:

```
apim/              APIM policy template (rendered per team by Terraform)
deploy/terraform/  network, AI services, APIM (+ azapi backend pool), Entra app roles, apps, monitoring, budget
platform_ai/       gateway (local stand-in for APIM), budgets (Redis Lua), RAG app, search backends
scripts/           corpus, eval, load test, fake backend, seed, diagrams
azure-pipelines.yml  test, checkov, image to ACR, plan and apply with approval
web/               teams, budgets and cost; assistant (React, shadcn/ui)
```

## Screenshots

<!-- gallery:screenshots:start -->
4 screenshots from local runs (showcase, not client data).

<table>
<tr><td width="50%" valign="top"><a href="docs/screenshots/1-teams-cost.png"><img src="docs/screenshots/1-teams-cost.png" alt="Teams, budgets and cost per team"></a><br><sub>Teams, budgets and cost per team</sub></td><td width="50%" valign="top"><a href="docs/screenshots/2-assistant.png"><img src="docs/screenshots/2-assistant.png" alt="Handbook assistant (RAG on AI Search) running behind the gateway"></a><br><sub>Handbook assistant (RAG on AI Search) running behind the gateway</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/3-handbook-eval.png"><img src="docs/screenshots/3-handbook-eval.png" alt="Handbook eval: 34 of 34 answers with the exact fact, right document in the top 4 every time, p50 0.71 s"></a><br><sub>Handbook eval: 34 of 34 answers with the exact fact, right document in the top 4 every time, p50 0.71 s</sub></td><td width="50%" valign="top"><a href="docs/screenshots/4-tests.png"><img src="docs/screenshots/4-tests.png" alt="11 tests: budget atomicity and limits, plus live gateway checks for keys, Entra tokens, audience and 429"></a><br><sub>11 tests: budget atomicity and limits, plus live gateway checks for keys, Entra tokens, audience and 429</sub></td></tr>
</table>
<!-- gallery:screenshots:end -->

## Architecture

<!-- gallery:architecture:start -->
Nine draw.io diagrams; source in `docs/diagrams/architecture.drawio`. Click for full size.

<table>
<tr><td width="33%" valign="top"><a href="docs/diagrams/1-context.png"><img src="docs/diagrams/1-context.png" alt="1. System context"></a><br><sub>1. System context</sub></td><td width="33%" valign="top"><a href="docs/diagrams/2-containers.png"><img src="docs/diagrams/2-containers.png" alt="2. Containers"></a><br><sub>2. Containers</sub></td><td width="33%" valign="top"><a href="docs/diagrams/3-deployment.png"><img src="docs/diagrams/3-deployment.png" alt="3. Deployment (Azure)"></a><br><sub>3. Deployment (Azure)</sub></td></tr>
<tr><td width="33%" valign="top"><a href="docs/diagrams/4-data-flow.png"><img src="docs/diagrams/4-data-flow.png" alt="4. Data flow"></a><br><sub>4. Data flow</sub></td><td width="33%" valign="top"><a href="docs/diagrams/5-sequence.png"><img src="docs/diagrams/5-sequence.png" alt="5. Sequence: a call through the gateway"></a><br><sub>5. Sequence: a call through the gateway</sub></td><td width="33%" valign="top"><a href="docs/diagrams/6-use-cases.png"><img src="docs/diagrams/6-use-cases.png" alt="6. Use cases"></a><br><sub>6. Use cases</sub></td></tr>
<tr><td width="33%" valign="top"><a href="docs/diagrams/7-modules.png"><img src="docs/diagrams/7-modules.png" alt="7. Modules"></a><br><sub>7. Modules</sub></td><td width="33%" valign="top"><a href="docs/diagrams/8-data-model.png"><img src="docs/diagrams/8-data-model.png" alt="8. ERD"></a><br><sub>8. ERD</sub></td><td width="33%" valign="top"><a href="docs/diagrams/9-state-machines.png"><img src="docs/diagrams/9-state-machines.png" alt="9. State machines"></a><br><sub>9. State machines</sub></td></tr>
</table>
<!-- gallery:architecture:end -->

## Run it

```sh
docker compose up -d db redis entra ollama
uv sync && uv run python scripts/serve.py platform_ai.gateway:app 8040 &   # creates the tables
uv run python scripts/seed.py                                     # 3 teams, budgets, keys
GATEWAY_URL=http://127.0.0.1:8040 uv run python scripts/serve.py platform_ai.rag:app 8041 &
uv run python scripts/eval_rag.py                                 # ingest + 34 questions
uv run pytest -q                                                  # unit + live gateway tests
cd web && npm ci && npm run dev                                   # http://localhost:5194
```

`scripts/serve.py` runs uvicorn on a SelectorEventLoop on Windows (psycopg's async pool cannot use the Proactor loop); elsewhere it is plain uvicorn.

## Cloud version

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

## Decisions

<!-- gallery:decisions:start -->
- [0001. API Management as the AI gateway, with a local stand-in](docs/adr/0001-apim-as-the-ai-gateway.md)
- [0002. No public exposure](docs/adr/0002-private-by-default.md)
- [0003. Token budgets and cost per team](docs/adr/0003-budgets-and-cost.md)
- [0004. The sample app: RAG on Azure AI Search, Postgres locally](docs/adr/0004-rag-on-ai-search.md)
<!-- gallery:decisions:end -->

## Limits

- The APIM policy has not run in a real APIM instance yet: it is checked by Terraform's render, not executed. The local gateway implements and tests the same behaviour.
- Model names and capacities are variables; available models differ by region.
- Token estimates use `o200k_base`; the local model's tokenizer differs, and the settle step corrects that.

## Todo (needs the owner)

- Azure subscription with Azure OpenAI access in two regions, an Entra tenant where an app registration can be created, then `terraform apply`.
- An Azure DevOps project with a workload-identity service connection and a self-hosted agent pool.
- GitHub Actions billing for the GitHub CI.
