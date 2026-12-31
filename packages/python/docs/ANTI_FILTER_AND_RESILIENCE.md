# Anti-Filter & Resilience

SoftBotPy provides built-in reliability primitives designed for unstable or filtered network environments without requiring a dedicated VPS.

## `SoftBotPyAntiFilter`

`SoftBotPyAntiFilter` coordinates:

- **DNS-over-HTTPS (DoH)** resolution (`DoHResolver`)
- **Multi-route failover** across direct and edge endpoints (such as the bundled Cloudflare Worker template in `packages/cloudflare-worker/`)
- **Error classification** (`classify_transport_error`) separating transient blocks/timeouts from permanent client errors
- **Offline outbox queueing** (`OfflineOutboxQueue`) to buffer messages during temporary drops

## `CircuitBreaker` & Cross-Platform Failover

When one messenger experiences outages, `CircuitBreaker` opens to stop wasting timeouts and `send_with_failover` routes delivery to the next healthy platform.

```python
from softbotpy import CircuitBreaker, select_healthy_platform

breakers = {
    "telegram": CircuitBreaker(failure_threshold=2, recovery_seconds=20),
    "bale": CircuitBreaker(failure_threshold=2, recovery_seconds=20),
    "rubika": CircuitBreaker(failure_threshold=2, recovery_seconds=20),
}
chosen = select_healthy_platform(["telegram", "bale", "rubika"], breakers)
```

## `PriorityMessageQueue`

An O(1) priority dispatcher supporting `CRITICAL`, `HIGH`, `NORMAL`, and `LOW` lanes plus idempotency keys to avoid duplicate sends during retries.
