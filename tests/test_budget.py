import asyncio

import fakeredis
import pytest

from platform_ai.budget import Budgets

NOW = 1_797_000_030.0  # 30 s into a minute


@pytest.fixture
def budgets():
    return Budgets(fakeredis.FakeAsyncRedis())


async def test_reserves_until_the_minute_limit_then_429(budgets):
    ok = await budgets.reserve("a", 600, tpm_limit=1000, quota=10_000, now=NOW)
    assert ok.allowed and ok.tpm_remaining == 400
    no = await budgets.reserve("a", 500, tpm_limit=1000, quota=10_000, now=NOW)
    assert not no.allowed and no.reason == "tpm" and no.retry_after == 30


async def test_a_new_minute_starts_fresh_but_the_month_does_not(budgets):
    await budgets.reserve("a", 900, tpm_limit=1000, quota=1500, now=NOW)
    nxt = await budgets.reserve("a", 900, tpm_limit=1000, quota=1500, now=NOW + 60)
    assert not nxt.allowed and nxt.reason == "quota"


async def test_settle_moves_the_reservation_to_real_usage(budgets):
    await budgets.reserve("a", 1000, tpm_limit=2000, quota=10_000, now=NOW)
    await budgets.settle("a", reserved=1000, actual=300, now=NOW)
    after = await budgets.reserve("a", 1600, tpm_limit=2000, quota=10_000, now=NOW)
    assert after.allowed, "the unused 700 went back"


async def test_teams_do_not_share_a_budget(budgets):
    await budgets.reserve("a", 1000, tpm_limit=1000, quota=10_000, now=NOW)
    assert (await budgets.reserve("b", 1000, tpm_limit=1000, quota=10_000, now=NOW)).allowed


async def test_concurrent_requests_never_pass_the_limit_together(budgets):
    results = await asyncio.gather(
        *[budgets.reserve("a", 100, tpm_limit=1000, quota=100_000, now=NOW) for _ in range(50)]
    )
    assert sum(r.allowed for r in results) == 10
