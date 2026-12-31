from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import httpx

from .models import PlatformId
from .queue import PriorityMessageQueue, QueuedMessage
from .resilience import BreakerState, CircuitBreaker

TransportMode = Literal["direct", "doh_direct", "relay_proxy", "domestic_fallback"]

DEFAULT_DOH_PROVIDERS: tuple[str, ...] = (
    "https://cloudflare-dns.com/dns-query",
    "https://dns.google/resolve",
    "https://dns.quad9.net:5053/dns-query",
)


@dataclass(slots=True, frozen=True)
class TransportEndpoint:
    id: str
    mode: TransportMode
    platform: PlatformId
    base_url: str
    priority: int = 1
    label: str = ""


class DoHResolver:
    """Async DNS-over-HTTPS resolver with in-memory TTL cache to bypass poisoned local UDP DNS."""

    __slots__ = ("providers", "_cache")

    def __init__(self, providers: Sequence[str] = DEFAULT_DOH_PROVIDERS) -> None:
        self.providers = tuple(providers)
        self._cache: dict[str, tuple[str, float]] = {}

    async def resolve_a(self, hostname: str, timeout: float = 3.0) -> str | None:
        now = time.monotonic()
        hit = self._cache.get(hostname)
        if hit and now < hit[1]:
            return hit[0]

        async with httpx.AsyncClient(http2=True, timeout=timeout) as client:
            for endpoint in self.providers:
                try:
                    resp = await client.get(
                        endpoint,
                        params={"name": hostname, "type": "A"},
                        headers={"Accept": "application/dns-json"},
                    )
                    resp.raise_for_status()
                    answers = resp.json().get("Answer") or []
                    for ans in answers:
                        if ans.get("type") == 1 and ans.get("data"):
                            ip = str(ans["data"])
                            ttl = max(30, min(600, int(ans.get("TTL", 120))))
                            self._cache[hostname] = (ip, now + ttl)
                            return ip
                except Exception:  # noqa: BLE001
                    continue
        return None


class TransportRouter:
    """Zero-VPS multi-route router switching across direct, DoH, relay/proxy, and domestic fallback."""

    __slots__ = ("_routes", "_breakers")

    def __init__(
        self,
        routes: Sequence[TransportEndpoint],
        failure_threshold: int = 2,
        recovery_timeout_ms: float = 15_000.0,
    ) -> None:
        self._routes = sorted(routes, key=lambda r: r.priority)
        self._breakers = {
            r.id: CircuitBreaker(failure_threshold=failure_threshold, recovery_timeout_ms=recovery_timeout_ms)
            for r in self._routes
        }

    def select_next(
        self,
        now_ms: float | None = None,
        allow_domestic_fallback: bool = True,
    ) -> TransportEndpoint | None:
        for route in self._routes:
            if not allow_domestic_fallback and route.mode == "domestic_fallback":
                continue
            if self._breakers[route.id].can_execute(now_ms):
                return route
        return None

    def report_success(self, route_id: str) -> None:
        breaker = self._breakers.get(route_id)
        if breaker:
            breaker.record_success()

    def report_failure(self, route_id: str, now_ms: float | None = None) -> None:
        breaker = self._breakers.get(route_id)
        if breaker:
            breaker.record_failure(now_ms)

    def get_state(self, route_id: str) -> BreakerState:
        breaker = self._breakers.get(route_id)
        return breaker.state if breaker else "CLOSED"


class OfflineOutboxQueue:
    """Store-and-forward queue keeping messages safe when every external route is unreachable."""

    __slots__ = ("_queue",)

    def __init__(self) -> None:
        self._queue = PriorityMessageQueue()

    def buffer(self, msg: QueuedMessage) -> bool:
        return self._queue.enqueue(msg)

    def flush(self, sender: Callable[[QueuedMessage], bool]) -> tuple[int, int]:
        retry_later: list[QueuedMessage] = []
        delivered = 0
        while len(self._queue) > 0:
            msg = self._queue.dequeue()
            if msg is None:
                break
            if sender(msg):
                delivered += 1
            else:
                retry_later.append(msg)
        for msg in retry_later:
            self._queue.enqueue(
                QueuedMessage(
                    id=msg.id,
                    chat_id=msg.chat_id,
                    text=msg.text,
                    priority=msg.priority,
                    idempotency_key=None,
                )
            )
        return delivered, len(retry_later)

    def __len__(self) -> int:
        return len(self._queue)
