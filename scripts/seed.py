"""Onboards three teams with budgets and a subscription key each (idempotent). Keys are local demo
values; in Azure they are APIM subscription keys and teams map to APIM products."""

import hashlib

import psycopg

from platform_ai import config

TEAMS = [
    # id, name, tokens per minute, monthly quota, deployments
    ("handbook", "Handbook assistant", 60_000, 20_000_000, ["chat", "embed"]),
    ("data-science", "Data science notebooks", 30_000, 5_000_000, ["chat", "embed"]),
    ("marketing", "Marketing copy", 8_000, 300_000, ["chat"]),
]
KEYS = {
    "handbook": "team-handbook-local-key",
    "data-science": "team-ds-local-key",
    "marketing": "team-marketing-local-key",
}

with psycopg.connect(config.DATABASE_URL, autocommit=True) as c:
    for t in TEAMS:
        c.execute(
            "INSERT INTO teams (id, name, tpm_limit, monthly_quota, deployments) VALUES (%s, %s, %s, %s, %s)"
            " ON CONFLICT (id) DO UPDATE SET name = excluded.name, tpm_limit = excluded.tpm_limit, monthly_quota = excluded.monthly_quota, deployments = excluded.deployments",
            t,
        )
    for team, key in KEYS.items():
        c.execute(
            "INSERT INTO api_keys (key_hash, team_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (hashlib.sha256(key.encode()).hexdigest(), team),
        )
print(f"{len(TEAMS)} teams seeded")
