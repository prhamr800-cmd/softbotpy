# Performance & Ultra Mode

SoftBotPy is designed for low-overhead, high-concurrency messaging across both Bot APIs and OTP/MTProto sessions.

## Installing Ultra Mode

```bash
pip install "softbotpy[ultra]"
```

| Dependency | Purpose | Impact |
| --- | --- | --- |
| `orjson` | Rust-backed JSON codec | Fast UTF-8 byte serialization for Bot API & Rubika/Bale OTP |
| `msgspec` | Fallback fast JSON codec | Used automatically if `orjson` is unavailable |
| `uvloop` | libuv event loop (Linux/macOS) | Replaces stdlib asyncio loop for lower dispatch latency |
| `cryptg` | C-extension AES-IGE | Accelerates Telegram MTProto encryption/decryption |
| `cryptography` | OpenSSL bindings | Accelerates AES-256-GCM (`SessionVault`) & AES-256-CBC (Rubika) |
| `telethon` | MTProto client | Real Telegram OTP & user session support |

## Centralized Single-Module Architecture (`_ops.py`)

Instead of defining or importing regexes, JSON codecs, endpoint builders, and cryptographic helpers separately in every module, SoftBotPy places them **once** inside `softbotpy/_ops.py`.

Benefits:

1. **Zero duplicate regex compilation** — All validation patterns compile exactly once.
2. **Single native lookup** — `softbotpy_native` (Rust PyO3 wheel) is probed once on import.
3. **Shared JSON fast path** — `client.py`, `otp.py`, and internal helpers all call `_ops.json_dumps` and `_ops.json_loads`.
4. **Minimal import overhead** — Heavy optional libraries (`telethon`, `cryptography`, `uvloop`) are imported lazily only when invoked.

## Inspecting Your Runtime Profile

```python
from softbotpy import get_runtime_profile

print(get_runtime_profile())
```

## Tuning `AsyncSoftBotPyClient.ultra(...)`

```python
client = AsyncSoftBotPyClient.ultra(
    "telegram",
    bot_token="YOUR_TOKEN",
    max_connections=800,
    keepalive_connections=400,
    timeout=12.0,
)
```

Defaults applied by `.ultra()`:

- `ultra_mode=True` (auto-calls `enable_turbo_loop()`)
- `max_connections=500`
- `keepalive_connections=250`
- `timeout=15.0`

## Optional Rust Native Core (`softbotpy_native`)

The repository ships a PyO3 crate under `packages/native/` implementing zero-regex:

- `normalize_phone`
- `is_valid_otp`
- `mask_session`
- `is_valid_token`
- `derive_rubika_secret`

When compiled with `maturin develop --release`, `_ops.py` detects and routes those calls directly to Rust.
