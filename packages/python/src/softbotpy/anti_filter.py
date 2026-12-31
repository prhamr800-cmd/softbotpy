from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Literal, TypeVar

from .errors import SoftBotPyError
from .models import PlatformId
from .queue import QueuedMessage
from .resilience import BreakerState, CircuitBreaker
from .transport import DoHResolver, OfflineOutboxQueue, TransportMode

T = TypeVar("T")

AntiFilterErrorKind = Literal[
    "DNS_BLOCKED",
    "TLS_RESET",
    "CONNECT_TIMEOUT",
    "RATE_LIMITED",
    "AUTH_INVALID",
    "UNKNOWN",
]


@dataclass(slots=True, frozen=True)
class AntiFilterRoute:
    id: str
    mode: TransportMode
    platform: PlatformId
    base_url: str
    priority: int = 1
    label: str = ""
    proxy_url: str | None = None


@dataclass(slots=True)
class AntiFilterRouteStats:
    route_id: str
    mode: TransportMode
    state: BreakerState = "CLOSED"
    ewma_latency_ms: float = 0.0
    successes: int = 0
    failures: int = 0
    last_error_kind: AntiFilterErrorKind | None = None


def classify_transport_error(exc: Exception) -> AntiFilterErrorKind:
    msg = str(exc).lower()
    if "401" in msg or "unauthorized" in msg or "invalid token" in msg:
        return "AUTH_INVALID"
    if "429" in msg or "flood_wait" in msg or "too many requests" in msg:
        return "RATE_LIMITED"
    if "getaddrinfo" in msg or "dns" in msg or "name or service not known" in msg:
        return "DNS_BLOCKED"
    if "reset" in msg or "tls" in msg or "ssl" in msg or "eof" in msg:
        return "TLS_RESET"
    if "timeout" in msg or "timed out" in msg:
        return "CONNECT_TIMEOUT"
    return "UNKNOWN"


class SoftBotPyAntiFilter:
    """Zero-VPS automatic anti-filter & continuity orchestrator for Telegram and domestic messengers."""

    __slots__ = ("_routes", "_breakers", "_stats", "doh", "outbox")

    def __init__(
        self,
        routes: Sequence[AntiFilterRoute],
        failure_threshold: int = 2,
        recovery_timeout_ms: float = 15_000.0,
    ) -> None:
        self._routes = sorted(routes, key=lambda r: r.priority)
        self._breakers = {
            r.id: CircuitBreaker(failure_threshold=failure_threshold, recovery_timeout_ms=recovery_timeout_ms)
            for r in self._routes
        }
        self._stats = {
            r.id: AntiFilterRouteStats(route_id=r.id, mode=r.mode)
            for r in self._routes
        }
        self.doh = DoHResolver()
        self.outbox = OfflineOutboxQueue()

    @classmethod
    def for_telegram(
        cls,
        relay_urls: Sequence[str] = (),
        proxy_urls: Sequence[str] = (),
        enable_domestic_fallback: bool = True,
        failure_threshold: int = 2,
        recovery_timeout_ms: float = 15_000.0,
    ) -> SoftBotPyAntiFilter:
        routes: list[AntiFilterRoute] = []
        p = 1
        for relay in relay_urls:
            clean = relay.strip().rstrip("/")
            if clean:
                routes.append(
                    AntiFilterRoute(
                        id=f"tg-relay-{p}",
                        mode="relay_proxy",
                        platform="telegram",
                        base_url=clean,
                        priority=p,
                        label=f"Relay #{p}",
                    )
                )
                p += 1
        for proxy in proxy_urls:
            clean = proxy.strip()
            if clean:
                routes.append(
                    AntiFilterRoute(
                        id=f"tg-proxy-{p}",
                        mode="relay_proxy",
                        platform="telegram",
                        base_url="https://api.telegram.org",
                        proxy_url=clean,
                        priority=p,
                        label=f"Proxy #{p}",
                    )
                )
                p += 1
        routes.append(
            AntiFilterRoute(
                id="tg-doh",
                mode="doh_direct",
                platform="telegram",
                base_url="https://api.telegram.org",
                priority=p,
                label="Telegram DoH",
            )
        )
        p += 1
        routes.append(
            AntiFilterRoute(
                id="tg-direct",
                mode="direct",
                platform="telegram",
                base_url="https://api.telegram.org",
                priority=p,
                label="Telegram Direct",
            )
        )
        if enable_domestic_fallback:
            routes.extend(
                [
                    AntiFilterRoute(
                        id="fb-bale",
                        mode="domestic_fallback",
                        platform="bale",
                        base_url="https://tapi.bale.ai",
                        priority=100,
                        label="Bale Fallback",
                    ),
                    AntiFilterRoute(
                        id="fb-soroush",
                        mode="domestic_fallback",
                        platform="soroush",
                        base_url="https://bot.splus.ir",
                        priority=101,
                        label="Soroush+ Fallback",
                    ),
                    AntiFilterRoute(
                        id="fb-rubika",
                        mode="domestic_fallback",
                        platform="rubika",
                        base_url="https://botapi.rubika.ir",
                        priority=102,
                        label="Rubika Fallback",
                    ),
                ]
            )
        return cls(
            routes,
            failure_threshold=failure_threshold,
            recovery_timeout_ms=recovery_timeout_ms,
        )

    def _score(self, route: AntiFilterRoute) -> float:
        st = self._stats[route.id]
        return st.ewma_latency_ms if st.ewma_latency_ms > 0 else float(route.priority * 25)

    def select_best_route(
        self,
        now_ms: float | None = None,
        allow_domestic_fallback: bool = True,
    ) -> AntiFilterRoute | None:
        healthy = [
            r
            for r in self._routes
            if (allow_domestic_fallback or r.mode != "domestic_fallback")
            and self._breakers[r.id].can_execute(now_ms)
        ]
        if not healthy:
            return None
        external = [r for r in healthy if r.mode != "domestic_fallback"]
        pool = external if external else healthy
        return min(pool, key=self._score)

    def record_success(self, route_id: str, latency_ms: float) -> None:
        breaker = self._breakers.get(route_id)
        st = self._stats.get(route_id)
        if breaker:
            breaker.record_success()
        if st:
            st.state = "CLOSED"
            st.successes += 1
            st.ewma_latency_ms = (
                latency_ms if st.ewma_latency_ms == 0 else (st.ewma_latency_ms * 0.7 + latency_ms * 0.3)
            )

    def record_failure(
        self,
        route_id: str,
        exc: Exception,
        now_ms: float | None = None,
    ) -> AntiFilterErrorKind:
        kind = classify_transport_error(exc)
        breaker = self._breakers.get(route_id)
        st = self._stats.get(route_id)
        if kind != "AUTH_INVALID" and breaker:
            breaker.record_failure(now_ms)
        if st:
            st.failures += 1
            st.last_error_kind = kind
            st.state = breaker.state if breaker else "CLOSED"
        return kind

    def get_route_stats(self) -> list[AntiFilterRouteStats]:
        return [self._stats[r.id] for r in self._routes]

    async def execute(
        self,
        executor: Callable[[AntiFilterRoute], Awaitable[T]],
        allow_domestic_fallback: bool = True,
        fallback_message: QueuedMessage | None = None,
    ) -> tuple[AntiFilterRoute, T]:
        tried: set[str] = set()
        last_error: Exception | None = None

        while len(tried) < len(self._routes):
            candidates = [
                r
                for r in self._routes
                if r.id not in tried
                and (allow_domestic_fallback or r.mode != "domestic_fallback")
                and self._breakers[r.id].can_execute()
            ]
            if not candidates:
                break
            candidates.sort(key=lambda r: (1 if r.mode == "domestic_fallback" else 0, self._score(r)))
            route = candidates[0]
            tried.add(route.id)
            t0 = time.monotonic()
            try:
                if route.mode == "doh_direct":
                    # Warm DoH cache before attempting direct HTTPS request
                    await self.doh.resolve_a("api.telegram.org")
                result = await executor(route)
                self.record_success(route.id, max(1.0, (time.monotonic() - t0) * 1000.0))
                return route, result
            except Exception as exc:  # noqa: BLE001
                kind = self.record_failure(route.id, exc)
                last_error = exc
                if kind == "AUTH_INVALID":
                    raise

        if fallback_message is not None:
            self.outbox.buffer(fallback_message)
        raise SoftBotPyError(
            "ALL_ANTI_FILTER_ROUTES_EXHAUSTED",
            f"All SoftBotPyAntiFilter routes failed: {last_error}",
        )
