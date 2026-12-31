# SoftBotPy

**SoftBotPy** is an ultra-fast, production-ready unified Python SDK for **Telegram**, **Bale**, **Soroush+**, and **Rubika**.

It provides a single, strictly typed interface for **Bot APIs**, **phone OTP login & encrypted session creation (MTProto / Client API)**, high-throughput **HTTP/2 connection pooling**, a **centralized single-module fast-path engine (`_ops.py`)**, **Circuit Breaker failover**, **O(1) priority queues**, and **VPS-free anti-filter transport routing (`SoftBotPyAntiFilter`)**.

---

## Why SoftBotPy?

- **One API across 4 messengers** — Switch between Telegram, Bale, Soroush+, and Rubika without rewriting authentication, routing, retries, or error handling.
- **Bot API + OTP & Session Login** — Authenticate with bot tokens or create and persist real user sessions via phone OTP (Telegram MTProto with C-speed `cryptg`, Rubika Client API with AES-256-CBC, Bale OTP hook, and strict guardrails for Soroush+).
- **Ultra Mode (`[ultra]`)** — Combine `orjson`, `msgspec`, `uvloop`, `telethon`, `cryptg`, and `cryptography` in a single extra and launch tuned clients with `AsyncSoftBotPyClient.ultra(...)`.
- **Centralized Hot-Path Engine (`_ops.py`)** — Precompiled regexes, endpoint builders, JSON codecs, phone normalization, OTP checks, session masking, Rubika key derivation/AES helpers, and optional Rust (`softbotpy_native`) bindings live in **one** internal module and are resolved once at import time instead of being re-defined across the codebase.
- **Encrypted Session Storage** — `SessionVault` seals session strings with **AES-256-GCM** and writes files with POSIX `0o600` permissions.
- **Built-in Resilience & Anti-Filter** — Includes `SoftBotPyAntiFilter` (DNS-over-HTTPS resolution, multi-route failover, offline outbox queue), Token Bucket rate limiting, Circuit Breakers, and idempotent priority queues.

---

## Installation

Choose the preset that matches your workload:

```bash
# Core Bot API SDK (httpx HTTP/2 + pydantic)
pip install softbotpy

# Fast JSON + AES-256-GCM SessionVault
pip install "softbotpy[fast]"

# Bot API + OTP / MTProto Session Login (telethon + cryptg + cryptography)
pip install "softbotpy[otp]"

# High-throughput Bot API (orjson + msgspec + cryptg + uvloop on Linux/macOS)
pip install "softbotpy[turbo]"

# ULTRA mode: Maximum speed + full OTP & MTProto session support
pip install "softbotpy[ultra]"

# Development & testing tools
pip install "softbotpy[dev]"
```

> **Note:** `uvloop` is automatically skipped on Windows via environment markers (`sys_platform != 'win32'`). On Linux and macOS it replaces the default asyncio loop for dramatically lower latency.

---

## Platform Capability Matrix

| Platform | Bot API | Phone OTP | Session String | 2FA Password | Encryption / Protocol | Notes |
| --- | :---: | :---: | :---: | :---: | --- | --- |
| **Telegram** | Yes | Yes | Yes | Yes | MTProto (`telethon` + `cryptg`) | Requires `api_id` & 32-char hex `api_hash` |
| **Rubika** | Yes | Yes | Yes | Optional | Client API v5 + AES-256-CBC | Requires Iranian mobile number (`989...`) |
| **Bale** | Yes | Hook | Yes | Optional | HTTPS `/auth/sendCode` & `/auth/signIn` | Supports custom `base_url` |
| **Soroush+** | Yes | No | Token/Saved | No | HTTPS Bot API | Raises explicit `AuthError` on phone OTP |

---

## Quick Start: Bot API

```python
import asyncio
from softbotpy import AsyncSoftBotPyClient, enable_turbo_loop

async def main() -> None:
    async with AsyncSoftBotPyClient(
        platform="telegram",
        bot_token="1234567890:AAH...",
    ) as client:
        me = await client.get_me()
        print(f"Connected as @{me.username}")

        msg = await client.send_message(chat_id="123456789", text="Hello from SoftBotPy!")
        print("Sent message ID:", msg.message_id)

enable_turbo_loop()
asyncio.run(main())
```

For synchronous scripts:

```python
from softbotpy import SoftBotPyClient

with SoftBotPyClient(platform="bale", bot_token="YOUR_BALE_TOKEN") as client:
    print(client.get_me().username)
```

---

## Quick Start: Ultra Mode with OTP & Session Creation

Use `AsyncSoftBotPyClient.ultra(...)` after installing `pip install "softbotpy[ultra]"`. It activates `uvloop` (when available), expands the HTTP/2 connection pool (`max_connections=500`, `keepalive_connections=250`), enables zero-overhead `_ops` JSON encoding/decoding, and supports both **Bot API** and **OTP/Session** login in one call.

### Telegram MTProto OTP + Encrypted Session Save

```python
import asyncio
from softbotpy import AsyncSoftBotPyClient, SessionVault

async def login_telegram() -> None:
    vault = SessionVault("change-this-strong-secret")  # or SessionVault.from_env()
    async with AsyncSoftBotPyClient.ultra(
        "telegram",
        phone="+989123456789",
        api_id=123456,
        api_hash="0123456789abcdef0123456789abcdef",
        session_vault=vault,
        # proxy_url="socks5://127.0.0.1:1080",  # optional
    ) as client:
        challenge = await client.auth.send_code()
        otp_code = input("Enter OTP code: ").strip()

        session = await client.auth.sign_in(
            challenge_id=challenge.challenge_id,
            code=otp_code,
            password=None,  # pass 2FA password if required
        )
        print("Session masked ID:", session.masked_id)
        client.auth.save_session("sessions/telegram.sess", session)

asyncio.run(login_telegram())
```

### Rubika Client API OTP

```python
import asyncio
from softbotpy import AsyncSoftBotPyClient, SessionVault

async def login_rubika() -> None:
    vault = SessionVault.from_env("SOFTBOTPY_SESSION_KEY")
    async with AsyncSoftBotPyClient.ultra(
        "rubika",
        phone="09123456789",  # auto-normalized to 989123456789
        session_vault=vault,
    ) as client:
        challenge = await client.auth.send_code()
        code = input("Enter Rubika SMS code: ").strip()
        session = await client.auth.sign_in(
            challenge_id=challenge.challenge_id,
            code=code,
        )
        client.auth.save_session("sessions/rubika.sess", session)

asyncio.run(login_rubika())
```

### Reusing a Saved Session

```python
from softbotpy import AsyncSoftBotPyClient, SessionVault

vault = SessionVault.from_env("SOFTBOTPY_SESSION_KEY")
token = vault.load_file("sessions/telegram.sess")

client = AsyncSoftBotPyClient.ultra(
    "telegram",
    api_id=123456,
    api_hash="0123456789abcdef0123456789abcdef",
    session=token,
    session_vault=vault,
)
```

---

## Checking Active Speed Accelerators

Inspect which fast backends are loaded inside the centralized `_ops.py` hub at runtime:

```python
from softbotpy import get_runtime_profile

print(get_runtime_profile())
# Example output:
# {'json': 'orjson', 'event_loop': 'uvloop', 'native_rust': True, 'cryptg': True, 'telethon': True, 'cryptography': True}
```

---

## Architecture: Centralized `_ops.py` Fast Path

Rather than scattering regex compilation, JSON encoder selection, endpoint assembly, and crypto helpers across every module, SoftBotPy consolidates them inside **`softbotpy/_ops.py`**:

- **Single lookup** for the optional Rust PyO3 accelerator (`softbotpy_native`).
- **Single JSON codec binding** (`orjson` -> `msgspec` -> stdlib `json`), reused by both Bot API requests and Rubika/Bale OTP calls.
- **Precompiled regexes** and pure-function validators (`normalize_phone`, `is_valid_otp`, `mask_session`, `derive_rubika_secret`).
- **Lazy heavy imports** (`cryptography`, `uvloop`, `telethon`) so cold import stays fast when an extra is not needed.

---

## High-Throughput Bulk Messaging

```python
async with AsyncSoftBotPyClient.ultra("telegram", bot_token="YOUR_TOKEN") as client:
    results = await client.send_bulk_messages(
        chat_ids=["1001", "1002", "1003", "1004"],
        text="Broadcast update",
        concurrency=32,
        parse_mode="HTML",
    )
    print(f"Delivered {len(results)} messages")
```

Built-in `TokenBucketRateLimiter` automatically paces requests to reduce `429 Too Many Requests` / `FLOOD_WAIT` errors, and retries honor upstream `Retry-After` headers with exponential backoff.

---

## Anti-Filter & Multi-Platform Failover

Use `SoftBotPyAntiFilter` to wrap calls with automatic DoH resolution, route health scoring, circuit breaking, and an offline outbox queue when routes fail:

```python
from softbotpy import AntiFilterRoute, SoftBotPyAntiFilter

guard = SoftBotPyAntiFilter(
    routes=[
        AntiFilterRoute(name="direct", base_url="https://api.telegram.org"),
        AntiFilterRoute(name="edge-relay", base_url="https://your-worker.workers.dev"),
    ]
)
```

For cross-platform delivery (e.g., Telegram -> Bale -> Soroush+ -> Rubika):

```python
from softbotpy import CircuitBreaker, send_with_failover

breakers = {
    "telegram": CircuitBreaker(failure_threshold=3, recovery_seconds=30),
    "bale": CircuitBreaker(failure_threshold=3, recovery_seconds=30),
}
```

---

## Error Handling

All SDK exceptions inherit from `SoftBotPyError` with structured fields (`code`, `message`, `platform`, `retryable`, `retry_after_ms`):

- `AuthError` — Invalid tokens, missing `api_id`/`api_hash`, unsupported phone OTP (e.g., Soroush+), expired challenge IDs, or missing Bot token for Bot API calls.
- `RateLimitError` — Upstream `429` / `FLOOD_WAIT` (retryable with `retry_after_ms`).
- `TimeoutError` — Network timeouts (retryable).
- `UnsupportedMethodError` — Method not implemented on the selected platform.

---

## Documentation Index

Full guides are bundled inside `docs/`:

- `docs/INDEX.md` — Overview and package layout
- `docs/OTP_AND_SESSIONS.md` — Telegram MTProto, Rubika AES-256-CBC, Bale OTP, 2FA, and `SessionVault`
- `docs/PERFORMANCE_AND_ULTRA.md` — `[ultra]`, `_ops.py` architecture, Rust PyO3 wheel build, and concurrency tuning
- `docs/ANTI_FILTER_AND_RESILIENCE.md` — `SoftBotPyAntiFilter`, DoH, Circuit Breakers, and Priority Queues
- `docs/API_REFERENCE.md` — Complete reference of exported classes, methods, and helpers

---

## Security Notes

- **Never commit** bot tokens, `api_hash`, session strings, or PyPI API tokens to version control.
- Always pass `SessionVault.from_env("SOFTBOTPY_SESSION_KEY")` in production so sessions are encrypted at rest with AES-256-GCM.
- Keep session directories excluded via `.gitignore` (`sessions/`, `*.sess`, `.env`).

---

## License

Released under the **MIT License**.
