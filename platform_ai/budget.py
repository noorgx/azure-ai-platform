"""Token budgets per team, enforced atomically in Redis.

Mirrors the APIM policies `llm-token-limit` (tokens per minute) and its quota: before forwarding,
the gateway reserves the estimated prompt tokens plus a completion allowance; after the response
the reservation is corrected to the real usage. One Lua script checks and reserves both counters,
so concurrent requests can never pass a budget together.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import redis.asyncio as redis

RESERVE = """
local tpm_key, month_key = KEYS[1], KEYS[2]
local want, tpm_limit, quota = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
local tpm_used = tonumber(redis.call('GET', tpm_key) or '0')
local month_used = tonumber(redis.call('GET', month_key) or '0')
if month_used + want > quota then return {2, tpm_used, month_used} end
if tpm_used + want > tpm_limit then return {1, tpm_used, month_used} end
redis.call('INCRBY', tpm_key, want)
redis.call('EXPIRE', tpm_key, 120)
redis.call('INCRBY', month_key, want)
redis.call('EXPIRE', month_key, 40 * 86400)
return {0, tpm_used + want, month_used + want}
"""


@dataclass
class Decision:
    allowed: bool
    reason: str | None  # "tpm" -> 429, "quota" -> 403
    tpm_remaining: int
    quota_remaining: int
    retry_after: int


class Budgets:
    def __init__(self, r: redis.Redis):
        self.r = r
        self._reserve = r.register_script(RESERVE)

    @staticmethod
    def keys(team: str, now: float | None = None) -> tuple[str, str]:
        t = time.gmtime(now if now is not None else time.time())
        minute = int((now if now is not None else time.time()) // 60)
        return f"tpm:{team}:{minute}", f"quota:{team}:{t.tm_year}{t.tm_mon:02d}"

    async def reserve(self, team: str, tokens: int, tpm_limit: int, quota: int, now: float | None = None) -> Decision:
        tpm_key, month_key = self.keys(team, now)
        code, tpm_used, month_used = await self._reserve(keys=[tpm_key, month_key], args=[tokens, tpm_limit, quota])
        retry = 60 - int((now if now is not None else time.time()) % 60)
        return Decision(
            allowed=code == 0,
            reason={0: None, 1: "tpm", 2: "quota"}[code],
            tpm_remaining=max(0, tpm_limit - int(tpm_used)),
            quota_remaining=max(0, quota - int(month_used)),
            retry_after=retry,
        )

    async def settle(self, team: str, reserved: int, actual: int, now: float | None = None) -> None:
        """Replaces the reservation with the real usage (can go up: long completions count in full)."""
        delta = actual - reserved
        if delta:
            tpm_key, month_key = self.keys(team, now)
            pipe = self.r.pipeline()
            pipe.incrby(tpm_key, delta)
            pipe.incrby(month_key, delta)
            await pipe.execute()

    async def usage(self, team: str) -> tuple[int, int]:
        tpm_key, month_key = self.keys(team)
        a, b = await self.r.mget(tpm_key, month_key)
        return int(a or 0), int(b or 0)
