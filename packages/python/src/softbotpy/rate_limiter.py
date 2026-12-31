from __future__ import annotations

import asyncio
import time


class TokenBucketRateLimiter:
    def __init__(self, rate_per_second: float = 20.0, burst: int = 30) -> None:
        self.rate_per_second = rate_per_second
        self.burst = float(burst)
        self._tokens = float(burst)
        self._last = time.monotonic()

    def try_acquire(self, cost: float = 1.0, now: float | None = None) -> tuple[bool, float]:
        current = time.monotonic() if now is None else now
        elapsed = max(0.0, current - self._last)
        self._tokens = min(self.burst, self._tokens + elapsed * self.rate_per_second)
        self._last = current
        if self._tokens >= cost:
            self._tokens -= cost
            return True, 0.0
        deficit = cost - self._tokens
        return False, deficit / self.rate_per_second

    async def acquire(self, cost: float = 1.0) -> None:
        while True:
            ok, wait_sec = self.try_acquire(cost)
            if ok:
                return
            await asyncio.sleep(max(0.005, wait_sec))
