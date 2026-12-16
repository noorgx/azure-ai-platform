"""AI gateway, local stand-in for Azure API Management's AI gateway policies (apim/policies/*.xml).

Same contract as the APIM front door of the platform:
- auth: an Entra ID (OIDC) bearer token validated against the issuer's JWKS, or a subscription key
  (`api-key` / `Ocp-Apim-Subscription-Key`); either one names the team
- per-team tokens-per-minute limit (429 + Retry-After) and monthly token quota (403), see budget.py
- Azure OpenAI URL shape: /openai/deployments/{deployment}/chat/completions|embeddings?api-version=...
- backend pool in priority order; a 429 or 5xx from a backend moves to the next one
- usage per call recorded for chargeback; Prometheus metrics by team and deployment
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from contextlib import asynccontextmanager

import httpx
import jwt
import redis.asyncio as aioredis
import tiktoken
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from . import config
from .budget import Budgets

TOKENS = Counter("gateway_tokens_total", "Tokens by team, deployment and kind", ["team", "deployment", "kind"])
REQUESTS = Counter("gateway_requests_total", "Requests by team and outcome", ["team", "outcome"])
OVERHEAD = Histogram(
    "gateway_overhead_seconds",
    "Time spent in the gateway itself",
    buckets=[0.0005, 0.001, 0.002, 0.005, 0.01, 0.025, 0.05, 0.1],
)
BACKEND_FAIL = Counter(
    "gateway_backend_failures_total", "Backend errors that moved to the next backend", ["backend", "status"]
)

ENC = tiktoken.get_encoding("o200k_base")
COMPLETION_ALLOWANCE = 512  # reserved when max_tokens is not given; settled to the real number after


SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (
    id text PRIMARY KEY,
    name text NOT NULL,
    tpm_limit integer NOT NULL CHECK (tpm_limit > 0),
    monthly_quota bigint NOT NULL CHECK (monthly_quota > 0),
    deployments text[] NOT NULL DEFAULT '{chat,embed}'
);
CREATE TABLE IF NOT EXISTS api_keys (
    key_hash text PRIMARY KEY,
    team_id text NOT NULL REFERENCES teams(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS usage (
    id bigserial PRIMARY KEY,
    team_id text NOT NULL REFERENCES teams(id),
    deployment text NOT NULL,
    prompt_tokens integer NOT NULL,
    completion_tokens integer NOT NULL,
    cost_usd numeric(14, 6) NOT NULL,
    status smallint NOT NULL,
    backend text,
    latency_ms integer NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS usage_team_time ON usage (team_id, at);
"""


class State:
    pool: AsyncConnectionPool
    redis: aioredis.Redis
    budgets: Budgets
    http: httpx.AsyncClient
    jwks: jwt.PyJWKClient | None
    teams: dict[str, dict]
    usage_q: asyncio.Queue


S = State()


async def load_teams() -> None:
    async with S.pool.connection() as c:
        rows = await (await c.execute("SELECT * FROM teams")).fetchall()
    S.teams = {r["id"]: r for r in rows}


async def usage_writer() -> None:
    """Writes usage rows in batches so the request path never waits on Postgres."""
    while True:
        batch = [await S.usage_q.get()]
        while not S.usage_q.empty() and len(batch) < 500:
            batch.append(S.usage_q.get_nowait())
        try:
            async with S.pool.connection() as c, c.cursor() as cur:
                await cur.executemany(
                    "INSERT INTO usage (team_id, deployment, prompt_tokens, completion_tokens, cost_usd, status, backend, latency_ms)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    batch,
                )
        except Exception as e:  # noqa: BLE001 - usage must not take the gateway down; the counter shows it
            REQUESTS.labels("-", f"usage_write_failed:{type(e).__name__}").inc()


@asynccontextmanager
async def lifespan(app: FastAPI):
    S.pool = AsyncConnectionPool(
        config.DATABASE_URL, min_size=2, max_size=10, kwargs={"row_factory": dict_row, "autocommit": True}, open=False
    )
    await S.pool.open()
    async with S.pool.connection() as c, c.transaction():
        # Several workers start at once: one creates the schema, the others wait.
        await c.execute("SELECT pg_advisory_xact_lock(4040)")
        await c.execute(SCHEMA)
    S.redis = aioredis.from_url(config.REDIS_URL)
    S.budgets = Budgets(S.redis)
    S.http = httpx.AsyncClient(timeout=httpx.Timeout(300, connect=5), limits=httpx.Limits(max_connections=200))
    try:
        S.jwks = jwt.PyJWKClient(f"{config.OIDC_ISSUER}/jwks", cache_keys=True, lifespan=3600)
    except Exception:  # noqa: BLE001 - keys are fetched lazily; an offline issuer only breaks bearer auth
        S.jwks = None
    S.usage_q = asyncio.Queue(maxsize=100_000)
    await load_teams()
    writer = asyncio.create_task(usage_writer())
    yield
    writer.cancel()
    await S.http.aclose()
    await S.pool.close()


app = FastAPI(title="AI gateway (local stand-in for APIM)", lifespan=lifespan)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


async def team_of(request: Request) -> dict:
    key = request.headers.get("api-key") or request.headers.get("ocp-apim-subscription-key")
    if key:
        async with S.pool.connection() as c:
            row = await (
                await c.execute("SELECT team_id FROM api_keys WHERE key_hash = %s", (hash_key(key),))
            ).fetchone()
        if not row:
            raise HTTPException(401, "invalid subscription key")
        team_id = row["team_id"]
    else:
        auth = request.headers.get("authorization", "")
        if not auth.lower().startswith("bearer ") or S.jwks is None:
            raise HTTPException(401, "missing bearer token or subscription key")
        token = auth.split(" ", 1)[1]
        try:
            signing = S.jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token, signing.key, algorithms=["RS256"], audience=config.OIDC_AUDIENCE, issuer=config.OIDC_ISSUER
            )
        except jwt.PyJWTError as e:
            raise HTTPException(401, f"invalid token: {e}") from e
        team_id = claims.get(config.TEAM_CLAIM)
        if isinstance(team_id, list):
            team_id = team_id[0] if team_id else None
    team = S.teams.get(team_id or "")
    if team is None:
        await load_teams()
        team = S.teams.get(team_id or "")
    if team is None:
        raise HTTPException(403, f"team {team_id!r} is not onboarded")
    return team


def estimate(body: dict, kind: str) -> int:
    """Prompt tokens as the gateway counts them before the call (APIM estimate-prompt-tokens)."""
    if kind == "embeddings":
        inp = body.get("input", "")
        texts = inp if isinstance(inp, list) else [inp]
        return sum(len(ENC.encode(str(t))) for t in texts)
    n = 0
    for m in body.get("messages", []):
        c = m.get("content", "")
        n += 4 + len(ENC.encode(c if isinstance(c, str) else json.dumps(c)))
    return n + 2


def cost(deployment: str, prompt: int, completion: int) -> float:
    pin, pout = config.PRICES.get(deployment, [0, 0])
    return round((prompt * pin + completion * pout) / 1_000_000, 6)


async def forward(path: str, body: dict, stream: bool):
    """Tries each backend in order; a 429 or 5xx moves on (APIM backend pool with circuit breaking)."""
    last = None
    for b in config.BACKENDS:
        try:
            req = S.http.build_request(
                "POST", f"{b['url']}/{path}", json=body, headers={"authorization": f"Bearer {b['key']}"}
            )
            resp = await S.http.send(req, stream=stream)
        except httpx.TransportError as e:
            BACKEND_FAIL.labels(b["name"], "transport").inc()
            last = (502, {"error": {"message": f"backend {b['name']} unreachable: {e}"}})
            continue
        if resp.status_code == 429 or resp.status_code >= 500:
            BACKEND_FAIL.labels(b["name"], str(resp.status_code)).inc()
            await resp.aread()
            last = (resp.status_code, resp.json() if resp.content else {})
            await resp.aclose()
            continue
        return b["name"], resp
    raise HTTPException(last[0] if last else 502, (last[1] if last else {"error": "no backend"}))


async def handle(request: Request, deployment: str, kind: str):
    started = time.perf_counter()
    team = await team_of(request)
    if deployment not in team["deployments"] or deployment not in config.DEPLOYMENTS:
        REQUESTS.labels(team["id"], "deployment_denied").inc()
        raise HTTPException(403, f"deployment {deployment!r} not allowed for team {team['id']}")
    body = await request.json()
    prompt_est = estimate(body, kind)
    allowance = (
        0
        if kind == "embeddings"
        else int(body.get("max_tokens") or body.get("max_completion_tokens") or COMPLETION_ALLOWANCE)
    )
    reserved = prompt_est + allowance
    d = await S.budgets.reserve(team["id"], reserved, team["tpm_limit"], team["monthly_quota"])
    headers = {"x-ratelimit-remaining-tokens": str(d.tpm_remaining), "x-quota-remaining-tokens": str(d.quota_remaining)}
    if not d.allowed:
        REQUESTS.labels(team["id"], d.reason).inc()
        if d.reason == "tpm":
            return JSONResponse(
                {"error": {"code": "429", "message": "Token limit per minute exceeded for your team."}},
                429,
                {**headers, "retry-after": str(d.retry_after)},
            )
        return JSONResponse(
            {"error": {"code": "403", "message": "Monthly token quota for your team is used up."}}, 403, headers
        )

    body["model"] = config.DEPLOYMENTS[deployment]
    stream = bool(body.get("stream"))
    if stream:
        body["stream_options"] = {"include_usage": True}
    path = "embeddings" if kind == "embeddings" else "chat/completions"
    gateway_time = time.perf_counter() - started
    try:
        backend, resp = await forward(path, body, stream)
    except HTTPException:
        await S.budgets.settle(team["id"], reserved, 0)
        REQUESTS.labels(team["id"], "backend_error").inc()
        raise
    OVERHEAD.observe(gateway_time)

    async def account(prompt: int, completion: int, status: int):
        await S.budgets.settle(team["id"], reserved, prompt + completion)
        TOKENS.labels(team["id"], deployment, "prompt").inc(prompt)
        TOKENS.labels(team["id"], deployment, "completion").inc(completion)
        REQUESTS.labels(team["id"], "ok" if status < 400 else str(status)).inc()
        latency = int((time.perf_counter() - started) * 1000)
        try:
            S.usage_q.put_nowait(
                (
                    team["id"],
                    deployment,
                    prompt,
                    completion,
                    cost(deployment, prompt, completion),
                    status,
                    backend,
                    latency,
                )
            )
        except asyncio.QueueFull:
            REQUESTS.labels(team["id"], "usage_dropped").inc()

    if not stream:
        data = resp.json()
        u = data.get("usage") or {}
        await account(int(u.get("prompt_tokens", prompt_est)), int(u.get("completion_tokens", 0)), resp.status_code)
        return JSONResponse(data, resp.status_code, headers)

    async def relay():
        usage = None
        async for line in resp.aiter_lines():
            if line.startswith("data: ") and '"usage"' in line:
                try:
                    usage = json.loads(line[6:]).get("usage") or usage
                except json.JSONDecodeError:
                    pass
            yield line + "\n"
        await resp.aclose()
        u = usage or {}
        await account(
            int(u.get("prompt_tokens", prompt_est)), int(u.get("completion_tokens", allowance)), resp.status_code
        )

    return StreamingResponse(relay(), resp.status_code, headers, media_type="text/event-stream")


@app.post("/openai/deployments/{deployment}/chat/completions")
async def chat(deployment: str, request: Request):
    return await handle(request, deployment, "chat")


@app.post("/openai/deployments/{deployment}/embeddings")
async def embeddings(deployment: str, request: Request):
    return await handle(request, deployment, "embeddings")


@app.get("/admin/usage")
async def usage(month: str | None = None):
    """Chargeback: tokens and cost per team for a month (YYYY-MM, default this month)."""
    month = month or time.strftime("%Y-%m", time.gmtime())
    async with S.pool.connection() as c:
        rows = await (
            await c.execute(
                """SELECT t.id AS team, t.name, t.tpm_limit, t.monthly_quota,
                          coalesce(sum(u.prompt_tokens), 0) AS prompt_tokens, coalesce(sum(u.completion_tokens), 0) AS completion_tokens,
                          coalesce(sum(u.cost_usd), 0)::float AS cost_usd, count(u.id) AS calls
                   FROM teams t LEFT JOIN usage u ON u.team_id = t.id AND to_char(u.at, 'YYYY-MM') = %s
                   GROUP BY t.id ORDER BY cost_usd DESC""",
                (month,),
            )
        ).fetchall()
    out = []
    for r in rows:
        tpm_now, month_used = await S.budgets.usage(r["team"])
        out.append(
            {
                **r,
                "tpm_used_now": tpm_now,
                "quota_used": month_used,
                "quota_used_share": round(month_used / r["monthly_quota"], 4),
            }
        )
    return {"month": month, "teams": out}


@app.get("/admin/usage/daily")
async def daily(days: int = 30, minutes: int = 60):
    """Tokens, cost and errors per team per time bucket (default 1 hour)."""
    async with S.pool.connection() as c:
        return await (
            await c.execute(
                """SELECT date_bin(make_interval(mins => %s), at, timestamptz '2000-01-01') AS hour, team_id AS team, sum(prompt_tokens + completion_tokens) AS tokens,
                          sum(cost_usd)::float AS cost_usd, count(*) FILTER (WHERE status >= 400) AS errors
                   FROM usage WHERE at > now() - make_interval(days => %s) GROUP BY 1, 2 ORDER BY 1""",
                (minutes, days),
            )
        ).fetchall()


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health")
async def health():
    await S.redis.ping()
    return {"ok": True, "backends": [b["name"] for b in config.BACKENDS]}
