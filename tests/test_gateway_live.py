"""Against the running gateway (local stack with the fake backends). Skipped when it is not up."""

import os

import httpx
import pytest

GW = os.environ.get("GATEWAY_URL", "http://localhost:8040")
ENTRA = os.environ.get("ENTRA_URL", "http://localhost:8042/entra")
CHAT = f"{GW}/openai/deployments/chat/chat/completions?api-version=2024-10-21"
# Same read timeout as the gateway's backend client: a local model can take more than httpx's 5 s default to load.
T = httpx.Timeout(300, connect=5)
BODY = {"messages": [{"role": "user", "content": "hello there"}], "max_tokens": 60}


def up() -> bool:
    try:
        return httpx.get(f"{GW}/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not up(), reason="gateway not running")


def token(client_id: str, scope: str = "api://ai-gateway/.default") -> str:
    r = httpx.post(
        f"{ENTRA}/token",
        data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": "x", "scope": scope},
    )
    return r.json()["access_token"]


def test_subscription_key_works_and_reports_remaining_tokens():
    r = httpx.post(CHAT, json=BODY, headers={"api-key": "team-handbook-local-key"}, timeout=T)
    assert r.status_code == 200
    assert int(r.headers["x-ratelimit-remaining-tokens"]) > 0


def test_unknown_key_is_refused():
    assert httpx.post(CHAT, json=BODY, headers={"api-key": "nope"}, timeout=T).status_code == 401


def test_entra_token_names_the_team():
    r = httpx.post(CHAT, json=BODY, headers={"authorization": f"Bearer {token('ds-notebooks')}"}, timeout=T)
    assert r.status_code == 200


def test_token_for_another_audience_is_refused():
    r = httpx.post(CHAT, json=BODY, headers={"authorization": f"Bearer {token('rogue', 'x')}"}, timeout=T)
    assert r.status_code == 401


def test_team_without_the_deployment_is_refused():
    r = httpx.post(
        f"{GW}/openai/deployments/embed/embeddings",
        json={"input": "x"},
        headers={"api-key": "team-marketing-local-key"},
    )
    assert r.status_code == 403


def test_minute_limit_answers_429_with_retry_after():
    # marketing has 8,000 tokens per minute. A reservation is settled to real usage after each call,
    # so the prompt itself has to be large: about 3,000 tokens a call.
    long = {"messages": [{"role": "user", "content": "word " * 3000}], "max_tokens": 50}
    codes = [httpx.post(CHAT, json=long, headers={"api-key": "team-marketing-local-key"}, timeout=T) for _ in range(4)]
    refused = [r for r in codes if r.status_code == 429]
    assert refused, [r.status_code for r in codes]
    assert 0 < int(refused[0].headers["retry-after"]) <= 60
