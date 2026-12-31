from __future__ import annotations

import asyncio
from typing import Any, Optional, Sequence

import httpx

from ._ops import (
    DEFAULT_HOSTS,
    build_endpoint_prefix,
    enable_turbo_loop,
    json_dumps,
    json_loads,
    resolve_endpoint,
)
from .auth import AuthChallenge, SessionHandle, SessionVault, validate_credentials
from .errors import AuthError, map_platform_error
from .models import BotProfile, ChatInfo, Message, PlatformId, RateLimitConfig, Update
from .otp import SessionAuth
from .rate_limiter import TokenBucketRateLimiter


class AsyncSoftBotPyClient:
    __slots__ = (
        "platform",
        "bot_token",
        "phone",
        "api_id",
        "api_hash",
        "auth_key",
        "private_key",
        "session",
        "base_url",
        "proxy_url",
        "session_vault",
        "max_retries",
        "ultra_mode",
        "auth",
        "_endpoint_prefix",
        "_rl_enabled",
        "_limiter",
        "_http",
        "_headers",
    )

    def __init__(
        self,
        platform: PlatformId,
        *,
        bot_token: Optional[str] = None,
        phone: Optional[str] = None,
        api_id: Optional[int] = None,
        api_hash: Optional[str] = None,
        auth_key: Optional[str] = None,
        private_key: Optional[str] = None,
        session: Optional[str] = None,
        base_url: Optional[str] = None,
        proxy_url: Optional[str] = None,
        rate_limit: Optional[RateLimitConfig] = None,
        session_vault: Optional[SessionVault] = None,
        max_connections: int = 200,
        keepalive_connections: int = 100,
        timeout: float = 20.0,
        max_retries: int = 3,
        ultra_mode: bool = False,
    ) -> None:
        validate_credentials(
            platform,
            bot_token=bot_token,
            phone=phone,
            api_id=api_id,
            api_hash=api_hash,
            auth_key=auth_key,
            session=session,
        )
        if ultra_mode:
            enable_turbo_loop()
            max_connections = max(max_connections, 500)
            keepalive_connections = max(keepalive_connections, 250)
            timeout = min(timeout, 15.0)
        self.platform = platform
        self.bot_token = bot_token or ""
        self.phone = phone
        self.api_id = api_id
        self.api_hash = api_hash
        self.auth_key = auth_key
        self.private_key = private_key
        self.session = session
        self.base_url = base_url
        self.proxy_url = proxy_url
        self.session_vault = session_vault
        self.max_retries = max_retries
        self.ultra_mode = ultra_mode
        self._endpoint_prefix = (
            build_endpoint_prefix(platform, self.bot_token, base_url)
            if self.bot_token
            else ""
        )
        self._headers = {"Content-Type": "application/json", "Accept": "application/json"}
        rl = rate_limit or RateLimitConfig()
        self._rl_enabled = rl.enabled
        self._limiter = TokenBucketRateLimiter(rl.rps, rl.burst)
        limits = httpx.Limits(
            max_connections=max_connections,
            max_keepalive_connections=keepalive_connections,
            keepalive_expiry=60.0,
        )
        self._http = httpx.AsyncClient(http2=True, limits=limits, timeout=timeout, proxy=proxy_url)
        self.auth = SessionAuth(self)

    @classmethod
    def ultra(cls, platform: PlatformId, **kwargs: Any) -> "AsyncSoftBotPyClient":
        kwargs.setdefault("ultra_mode", True)
        kwargs.setdefault("max_connections", 500)
        kwargs.setdefault("keepalive_connections", 250)
        kwargs.setdefault("timeout", 15.0)
        return cls(platform, **kwargs)

    async def __aenter__(self) -> "AsyncSoftBotPyClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    async def close(self) -> None:
        await self.auth.close()
        await self._http.aclose()

    def export_session(self) -> str:
        return self.auth.export_session()

    async def call(self, method: str, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        if not self._endpoint_prefix:
            raise AuthError("AUTH_INVALID", "bot_token required for Bot API calls; use client.auth for otp/session", self.platform)
        url = self._endpoint_prefix + method
        encoded = json_dumps(payload) if payload else b"{}"
        attempt = 0
        while True:
            if self._rl_enabled:
                await self._limiter.acquire()
            resp = await self._http.post(url, content=encoded, headers=self._headers)
            if resp.status_code < 400:
                data = json_loads(resp.content)
                return data.get("result", data)
            retry_after = float(resp.headers.get("Retry-After", "0")) or None
            err = map_platform_error(self.platform, resp.status_code, retry_after)
            if not err.retryable or attempt >= self.max_retries:
                raise err
            wait_sec = (err.retry_after_ms or int(250 * (2 ** attempt))) / 1000.0
            await asyncio.sleep(wait_sec)
            attempt += 1

    async def send_bulk_messages(
        self,
        chat_ids: Sequence[str | int],
        text: str,
        *,
        concurrency: int = 16,
        parse_mode: Optional[str] = None,
    ) -> list[Message]:
        sem = asyncio.Semaphore(max(1, concurrency))

        async def _send_one(cid: str | int) -> Message:
            async with sem:
                return await self.send_message(cid, text, parse_mode=parse_mode)

        return await asyncio.gather(*(_send_one(c) for c in chat_ids))

    async def get_me(self) -> BotProfile:
        data = await self.call("getMe")
        return BotProfile(
            platform=self.platform,
            id=str(data.get("id", data.get("bot_id", ""))),
            username=data.get("username"),
            first_name=data.get("first_name") or data.get("title"),
            raw=data,
        )

    async def send_message(self, chat_id: str | int, text: str, parse_mode: Optional[str] = None) -> Message:
        body: dict[str, Any] = {"chat_id": str(chat_id), "text": text}
        if parse_mode and self.platform in ("telegram", "bale"):
            body["parse_mode"] = parse_mode
        data = await self.call("sendMessage", body)
        return Message(
            platform=self.platform,
            message_id=str(data.get("message_id", "")),
            chat_id=str(chat_id),
            text=text,
            raw=data,
        )

    async def get_chat(self, chat_id: str | int) -> ChatInfo:
        data = await self.call("getChat", {"chat_id": str(chat_id)})
        return ChatInfo(
            platform=self.platform,
            chat_id=str(data.get("id", chat_id)),
            title=data.get("title"),
            username=data.get("username"),
            chat_type=str(data.get("type", "private")),
            raw=data,
        )

    async def get_updates(self, offset: Optional[int | str] = None, timeout: int = 25) -> list[Update]:
        payload: dict[str, Any] = {"timeout": timeout}
        if offset is not None:
            payload["offset"] = offset
        data = await self.call("getUpdates", payload)
        items = data if isinstance(data, list) else data.get("updates", [])
        return [Update(platform=self.platform, update_id=str(u.get("update_id", i)), raw=u) for i, u in enumerate(items)]

    async def set_webhook(self, url: str, secret_token: Optional[str] = None) -> bool:
        body: dict[str, Any] = {"url": url}
        if secret_token:
            body["secret_token"] = secret_token
        await self.call("setWebhook", body)
        return True


class _SyncAuthProxy:
    def __init__(self, auth: SessionAuth) -> None:
        self._auth = auth

    def send_code(self, phone: Optional[str] = None) -> AuthChallenge:
        return asyncio.run(self._auth.send_code(phone))

    def sign_in(
        self,
        challenge_id: str,
        code: str,
        *,
        password: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> SessionHandle:
        return asyncio.run(self._auth.sign_in(challenge_id=challenge_id, code=code, password=password, phone=phone))

    def export_session(self) -> str:
        return self._auth.export_session()


class SoftBotPyClient:
    def __init__(self, platform: PlatformId, **kwargs: Any) -> None:
        self._async = AsyncSoftBotPyClient(platform, **kwargs)
        self.auth = _SyncAuthProxy(self._async.auth)

    @classmethod
    def ultra(cls, platform: PlatformId, **kwargs: Any) -> "SoftBotPyClient":
        kwargs.setdefault("ultra_mode", True)
        kwargs.setdefault("max_connections", 500)
        kwargs.setdefault("keepalive_connections", 250)
        kwargs.setdefault("timeout", 15.0)
        return cls(platform, **kwargs)

    def __enter__(self) -> "SoftBotPyClient":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def close(self) -> None:
        asyncio.run(self._async.close())

    def get_me(self) -> BotProfile:
        return asyncio.run(self._async.get_me())

    def send_message(self, chat_id: str | int, text: str, parse_mode: Optional[str] = None) -> Message:
        return asyncio.run(self._async.send_message(chat_id, text, parse_mode))
