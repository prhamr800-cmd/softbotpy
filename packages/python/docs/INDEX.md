# SoftBotPy Documentation

Welcome to the official documentation for **SoftBotPy** — the ultra-fast unified messaging SDK for **Telegram**, **Bale**, **Soroush+**, and **Rubika**.

## Guides

1. [OTP Login & Encrypted Sessions](./OTP_AND_SESSIONS.md)
   - Telegram MTProto (`telethon` + `cryptg`)
   - Rubika Client API v5 (AES-256-CBC)
   - Bale OTP endpoints & Soroush+ guardrails
   - `SessionVault` (AES-256-GCM at-rest encryption)
2. [Performance & Ultra Mode](./PERFORMANCE_AND_ULTRA.md)
   - `pip install "softbotpy[ultra]"`
   - Centralized `_ops.py` hot-path hub
   - `uvloop`, `orjson`, `msgspec`, HTTP/2 pooling, and Rust PyO3 accelerator
3. [Anti-Filter & Resilience](./ANTI_FILTER_AND_RESILIENCE.md)
   - `SoftBotPyAntiFilter` multi-route failover (no VPS required)
   - `DoHResolver`, `OfflineOutboxQueue`, `CircuitBreaker`, and `PriorityMessageQueue`
4. [API Reference](./API_REFERENCE.md)
   - Complete list of exported clients, helpers, dataclasses, and exceptions

## Package Layout

```text
src/softbotpy/
  _ops.py          # Centralized hot-path hub (JSON, regex, Rust, OTP, AES)
  client.py        # AsyncSoftBotPyClient, SoftBotPyClient, .ultra() preset
  otp.py           # SessionAuth (Telegram MTProto, Rubika, Bale)
  auth.py          # AuthChallenge, SessionHandle, SessionVault, validation
  anti_filter.py   # SoftBotPyAntiFilter & error classification
  transport.py     # DoHResolver, TransportRouter, OfflineOutboxQueue
  resilience.py    # CircuitBreaker & cross-platform failover
  queue.py         # O(1) PriorityMessageQueue with idempotency keys
  rate_limiter.py  # TokenBucketRateLimiter
  bot.py           # Bot router / command context
  stories.py       # StoriesAPI helper
  plugins.py       # Adapter registry & middleware pipeline
  models.py        # Typed dataclasses
  errors.py        # Unified exception hierarchy
```
