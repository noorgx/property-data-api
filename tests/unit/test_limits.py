import pytest

from propdata.api.limits import PLANS, Limiter


class FakeRedis:
    """Implements the two INCR + EXPIRE calls the Lua script makes."""

    def __init__(self):
        self.data = {}

    def register_script(self, _lua):
        async def run(keys):
            out = []
            for k in keys:
                self.data[k] = self.data.get(k, 0) + 1
                out.append(self.data[k])
            return out
        return run


@pytest.mark.asyncio
async def test_free_plan_allows_60_a_minute_then_429_with_retry_after():
    lim = Limiter(FakeRedis())
    t = 1_700_000_000.0
    verdicts = [await lim.hit(1, "free", now=t) for _ in range(61)]
    assert all(v.allowed for v in verdicts[:60])
    last = verdicts[60]
    assert not last.allowed and last.reason == "rate limit"
    assert last.headers()["Retry-After"] == str(60 - int(t % 60))
    assert last.headers()["X-RateLimit-Remaining"] == "0"


@pytest.mark.asyncio
async def test_new_minute_resets_rate_but_not_daily_quota():
    lim = Limiter(FakeRedis())
    t = 1_700_000_000.0
    for _ in range(60):
        await lim.hit(1, "free", now=t)
    v = await lim.hit(1, "free", now=t + 60)
    assert v.allowed and v.day_used == 61


@pytest.mark.asyncio
async def test_daily_quota_blocks_even_with_minute_headroom():
    r = FakeRedis()
    lim = Limiter(r)
    t = 1_700_000_000.0
    day = __import__("time").strftime("%Y%m%d", __import__("time").gmtime(t))
    r.data[f"quota:1:{day}"] = PLANS["free"]["per_day"]
    v = await lim.hit(1, "free", now=t)
    assert not v.allowed and v.reason == "daily quota used up"


@pytest.mark.asyncio
async def test_keys_are_counted_separately():
    lim = Limiter(FakeRedis())
    for _ in range(60):
        await lim.hit(1, "free", now=1_700_000_000.0)
    assert (await lim.hit(2, "free", now=1_700_000_000.0)).allowed
