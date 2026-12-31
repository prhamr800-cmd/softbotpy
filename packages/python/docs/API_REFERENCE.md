# API Reference

## Clients

- `AsyncSoftBotPyClient(platform, *, bot_token=None, phone=None, api_id=None, api_hash=None, auth_key=None, session=None, base_url=None, proxy_url=None, rate_limit=None, session_vault=None, max_connections=200, keepalive_connections=100, timeout=20.0, max_retries=3, ultra_mode=False)`
- `AsyncSoftBotPyClient.ultra(platform, **kwargs)` — High-throughput preset with OTP + Bot support.
- `SoftBotPyClient(platform, **kwargs)` / `SoftBotPyClient.ultra(platform, **kwargs)` — Synchronous wrapper.

### Key Client Methods

- `await call(method, payload=None)`
- `await get_me() -> BotProfile`
- `await send_message(chat_id, text, parse_mode=None) -> Message`
- `await send_bulk_messages(chat_ids, text, *, concurrency=16, parse_mode=None) -> list[Message]`
- `await get_chat(chat_id) -> ChatInfo`
- `await get_updates(offset=None, timeout=25) -> list[Update]`
- `await set_webhook(url, secret_token=None) -> bool`
- `export_session() -> str`
- `await close() -> None`

## Authentication & Sessions (`client.auth`)

- `await send_code(phone=None) -> AuthChallenge`
- `await sign_in(*, challenge_id, code, password=None, phone=None) -> SessionHandle`
- `save_session(path, handle=None) -> Path`
- `load_session(path) -> SessionHandle`
- `export_session() -> str`

## `SessionVault`

- `SessionVault(secret: str)`
- `SessionVault.from_env(env_var="SOFTBOTPY_SESSION_KEY")`
- `seal(plaintext: str) -> str`
- `open(sealed: str) -> str`
- `save_file(path, plaintext) -> Path`
- `load_file(path) -> str`

## Centralized Fast-Path Helpers (`_ops.py`)

- `enable_turbo_loop() -> bool`
- `get_runtime_profile() -> dict[str, Any]`
- `normalize_phone(raw, platform) -> str`
- `is_valid_otp(code) -> bool`
- `mask_session(token) -> str`
- `derive_rubika_secret(auth_key) -> str`

## Resilience, Queue & Anti-Filter

- `SoftBotPyAntiFilter`, `AntiFilterRoute`, `AntiFilterRouteStats`, `classify_transport_error`
- `DoHResolver`, `TransportMode`, `TransportEndpoint`, `TransportRouter`, `OfflineOutboxQueue`
- `CircuitBreaker`, `BreakerState`, `select_healthy_platform`, `send_with_failover`
- `PriorityMessageQueue`, `MessagePriority`, `QueuedMessage`
- `TokenBucketRateLimiter`

## Exceptions

- `SoftBotPyError` (base class with `code`, `platform`, `retryable`, `retry_after_ms`)
- `AuthError`
- `RateLimitError`
- `TimeoutError`
- `UnsupportedMethodError`
