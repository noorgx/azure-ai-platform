"""Gateway under load, against the fake backends (so the numbers are the gateway's own):
1. throughput and added latency: a team with no practical limit, vs calling the backend directly
2. budget accuracy: 64 clients hammer a team limited to 50,000 tokens per minute for 3 full minutes;
   tokens admitted per minute (from the usage of 200 responses) are compared with the limit
3. failover: the primary backend answers 429 to 30% of calls; client success rate and failovers
Usage: uv run python scripts/load_gateway.py  -> artifacts/load_gateway.json"""

import asyncio
import json
import statistics
import time
from collections import defaultdict
from pathlib import Path

import httpx
import psycopg

from platform_ai import config

GW = "http://localhost:8040/openai/deployments/chat/chat/completions?api-version=2024-10-21"
DIRECT = "http://127.0.0.1:8051/v1/chat/completions"
ROOT = Path(__file__).resolve().parent.parent

with psycopg.connect(config.DATABASE_URL, autocommit=True) as c:
    for tid, tpm in [("load-unlimited", 1_000_000_000), ("load-50k", 50_000)]:
        c.execute(
            "INSERT INTO teams (id, name, tpm_limit, monthly_quota) VALUES (%s, %s, %s, 100000000000) ON CONFLICT (id) DO UPDATE SET tpm_limit = excluded.tpm_limit",
            (tid, tid, tpm),
        )
        c.execute(
            "INSERT INTO api_keys (key_hash, team_id) VALUES (encode(sha256(%s::bytea), 'hex'), %s) ON CONFLICT DO NOTHING",
            (f"key-{tid}", tid),
        )


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(len(xs) * q))], 1) if xs else None


async def blast(url: str, headers: dict, body: dict, workers: int, seconds: float):
    lat, codes, admitted = [], defaultdict(int), defaultdict(int)
    end = time.time() + seconds
    async with httpx.AsyncClient(timeout=30, limits=httpx.Limits(max_connections=workers)) as cl:

        async def w():
            while time.time() < end:
                t = time.perf_counter()
                r = await cl.post(url, json=body, headers=headers)
                lat.append((time.perf_counter() - t) * 1000)
                codes[r.status_code] += 1
                if r.status_code == 200:
                    u = r.json()["usage"]
                    admitted[int(time.time() // 60)] += u["prompt_tokens"] + u["completion_tokens"]
                elif r.status_code == 429:
                    await asyncio.sleep(min(2, float(r.headers.get("retry-after", "1"))))

        await asyncio.gather(*[w() for _ in range(workers)])
    return lat, dict(codes), dict(admitted)


async def main():
    body = {
        "messages": [{"role": "user", "content": "Summarize the travel policy for a new hire in three bullet points."}],
        "max_tokens": 60,
    }
    out = {}

    lat_d, codes_d, _ = await blast(DIRECT, {}, {**body, "model": "x"}, 32, 15)
    lat_g, codes_g, _ = await blast(GW, {"api-key": "key-load-unlimited"}, body, 32, 15)
    out["throughput"] = {
        "workers": 32,
        "direct_rps": round(len(lat_d) / 15),
        "gateway_rps": round(len(lat_g) / 15),
        "direct_ms": {"p50": pct(lat_d, 0.5), "p95": pct(lat_d, 0.95)},
        "gateway_ms": {"p50": pct(lat_g, 0.5), "p95": pct(lat_g, 0.95), "p99": pct(lat_g, 0.99)},
        "added_ms_p50": round(pct(lat_g, 0.5) - pct(lat_d, 0.5), 1),
        "gateway_codes": codes_g,
    }
    print(json.dumps(out["throughput"]), flush=True)

    # Start at a minute boundary so three full minutes are measured.
    await asyncio.sleep(60 - time.time() % 60 + 0.5)
    big = {"messages": [{"role": "user", "content": "word " * 500}], "max_tokens": 60}
    _, codes_b, admitted = await blast(GW, {"api-key": "key-load-50k"}, big, 64, 180)
    full = {m: v for m, v in admitted.items()}
    minutes = sorted(full)[:3]
    out["budget"] = {
        "limit_tokens_per_minute": 50_000,
        "admitted_per_minute": [full[m] for m in minutes],
        "max_over_limit_share": round(max(full[m] for m in minutes) / 50_000 - 1, 4),
        "codes": codes_b,
    }
    print(json.dumps(out["budget"]), flush=True)

    fails = httpx.get("http://localhost:8040/metrics").text
    failovers = sum(
        float(line.split()[-1]) for line in fails.splitlines() if line.startswith("gateway_backend_failures_total{")
    )
    out["failover"] = {
        "primary_429_rate": 0.3,
        "client_success_rate": round(codes_g.get(200, 0) / max(1, sum(codes_g.values())), 4),
        "backend_failures_moved_to_next": int(failovers),
    }
    out["throughput"]["mean_gateway_ms"] = round(statistics.mean(lat_g), 1)
    (ROOT / "artifacts").mkdir(exist_ok=True)
    (ROOT / "artifacts/load_gateway.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


asyncio.run(main())
