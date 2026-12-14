"""Per-key rate limit (per minute) and quota (per UTC day) in Redis, checked and counted in one atomic Lua call."""

import time
from dataclasses import dataclass

PLANS = {"free": {"per_minute": 60, "per_day": 1_000}, "pro": {"per_minute": 600, "per_day": 100_000},
         "enterprise": {"per_minute": 60_000, "per_day": 10_000_000}}

LUA = """
local m = redis.call('INCR', KEYS[1]); if m == 1 then redis.call('EXPIRE', KEYS[1], 60) end
local d = redis.call('INCR', KEYS[2]); if d == 1 then redis.call('EXPIRE', KEYS[2], 90000) end
return {m, d}
"""


@dataclass
class Verdict:
    allowed: bool
    limit: int
    remaining: int
    reset_s: int
    day_used: int
    day_limit: int
    reason: str = ""

    def headers(self) -> dict[str, str]:
        h = {"X-RateLimit-Limit": str(self.limit), "X-RateLimit-Remaining": str(max(self.remaining, 0)),
             "X-RateLimit-Reset": str(self.reset_s), "X-Quota-Limit": str(self.day_limit),
             "X-Quota-Remaining": str(max(self.day_limit - self.day_used, 0))}
        if not self.allowed:
            h["Retry-After"] = str(self.reset_s)
        return h


class Limiter:
    def __init__(self, redis):
        self.redis = redis
        self.script = redis.register_script(LUA)

    async def hit(self, key_id: int, plan: str, now: float | None = None) -> Verdict:
        now = now or time.time()
        minute, day = int(now // 60), time.strftime("%Y%m%d", time.gmtime(now))
        m, d = await self.script(keys=[f"rl:{key_id}:{minute}", f"quota:{key_id}:{day}"])
        p = PLANS[plan]
        if d > p["per_day"]:
            reset = 86400 - int(now % 86400)
            return Verdict(False, p["per_minute"], p["per_minute"] - m, reset, d, p["per_day"], "daily quota used up")
        return Verdict(m <= p["per_minute"], p["per_minute"], p["per_minute"] - m, 60 - int(now % 60), d, p["per_day"],
                       "" if m <= p["per_minute"] else "rate limit")
