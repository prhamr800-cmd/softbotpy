from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Literal, TypeVar

from .errors import SoftBotPyError
from .models import PlatformId

BreakerState = Literal["CLOSED", "OPEN", "HALF_OPEN"]
T = TypeVar("T")


class CircuitBreaker:
    """Zero-allocation finite-state circuit breaker for upstream platform protection."""

    __slots__ = ("failure_threshold", "recovery_timeout_ms", "state", "_failures", "_opened_at_ms")

    def __init__(self, failure_threshold: int = 3, recovery_timeout_ms: float = 15_000.0) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout_ms = recovery_timeout_ms
        self.state: BreakerState = "CLOSED"
        self._failures = 0
        self._opened_at_ms = 0.0

    def can_execute(self, now_ms: float | None = None) -> bool:
        ts = now_ms if now_ms is not None else time.monotonic() * 1000.0
        if self.state == "CLOSED":
            return True
        if self.state == "OPEN" and (ts - self._opened_at_ms) >= self.recovery_timeout_ms:
            self.state = "HALF_OPEN"
            return True
        return self.state == "HALF_OPEN"

    def record_success(self) -> None:
        self._failures = 0
        self.state = "CLOSED"

    def record_failure(self, now_ms: float | None = None) -> None:
        ts = now_ms if now_ms is not None else time.monotonic() * 1000.0
        self._failures += 1
        if self.state == "HALF_OPEN" or self._failures >= self.failure_threshold:
            self.state = "OPEN"
            self._opened_at_ms = ts


def select_healthy_platform(
    order: Sequence[PlatformId],
    breakers: dict[PlatformId, CircuitBreaker],
    now_ms: float | None = None,
) -> PlatformId | None:
    for pid in order:
        breaker = breakers.get(pid)
        if breaker is None or breaker.can_execute(now_ms):
            return pid
    return None


async def send_with_failover(
    order: Sequence[PlatformId],
    breakers: dict[PlatformId, CircuitBreaker],
    executor: Callable[[PlatformId], Awaitable[T]],
) -> tuple[PlatformId, T]:
    last_error: Exception | None = None
    for pid in order:
        breaker = breakers.setdefault(pid, CircuitBreaker())
        if not breaker.can_execute():
            continue
        try:
            result = await executor(pid)
            breaker.record_success()
            return pid, result
        except Exception as exc:  # noqa: BLE001
            breaker.record_failure()
            last_error = exc
    raise SoftBotPyError(
        "ALL_PLATFORMS_UNAVAILABLE",
        f"Every platform in failover chain failed: {last_error}",
    )
