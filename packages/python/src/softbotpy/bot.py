from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

from .client import AsyncSoftBotPyClient


@dataclass(slots=True)
class BotContext:
    client: AsyncSoftBotPyClient
    chat_id: str
    message_id: str
    text: str
    raw: dict[str, Any]
    callback_id: Optional[str] = None
    callback_data: Optional[str] = None

    async def reply(self, text: str, parse_mode: Optional[str] = None) -> Any:
        return await self.client.send_message(self.chat_id, text, parse_mode=parse_mode)

    async def answer(self, text: str = "", show_alert: bool = False) -> Any:
        if not self.callback_id:
            return False
        return await self.client.call(
            "answerCallbackQuery",
            {"callback_query_id": self.callback_id, "text": text, "show_alert": show_alert},
        )


Handler = Callable[[BotContext], Awaitable[Any]]


class SoftBotPyBot:
    """High-speed unified bot router for Telegram, Bale, Soroush+, and Rubika."""

    def __init__(self, client: AsyncSoftBotPyClient) -> None:
        self.client = client
        self._commands: dict[str, Handler] = {}
        self._messages: list[tuple[Optional[re.Pattern[str]], Handler]] = []
        self._callbacks: list[tuple[re.Pattern[str], Handler]] = []

    def command(self, name: str) -> Callable[[Handler], Handler]:
        clean = name.lstrip("/").lower()

        def decorator(fn: Handler) -> Handler:
            self._commands[clean] = fn
            return fn

        return decorator

    def on_message(self, pattern: Optional[str] = None) -> Callable[[Handler], Handler]:
        compiled = re.compile(pattern) if pattern else None

        def decorator(fn: Handler) -> Handler:
            self._messages.append((compiled, fn))
            return fn

        return decorator

    def on_callback(self, pattern: str) -> Callable[[Handler], Handler]:
        compiled = re.compile(pattern)

        def decorator(fn: Handler) -> Handler:
            self._callbacks.append((compiled, fn))
            return fn

        return decorator

    async def dispatch_update(self, update: dict[str, Any]) -> None:
        cb = update.get("callback_query")
        if cb:
            data = str(cb.get("data", ""))
            msg = cb.get("message") or {}
            ctx = BotContext(
                client=self.client,
                chat_id=str((msg.get("chat") or {}).get("id", "")),
                message_id=str(msg.get("message_id", "")),
                text=str(msg.get("text", "")),
                callback_id=str(cb.get("id", "")),
                callback_data=data,
                raw=update,
            )
            for rx, fn in self._callbacks:
                if rx.search(data):
                    await fn(ctx)
            return

        msg = update.get("message") or update.get("new_message") or {}
        if not msg:
            return
        text = str(msg.get("text", ""))
        ctx = BotContext(
            client=self.client,
            chat_id=str((msg.get("chat") or {}).get("id", msg.get("chat_id", ""))),
            message_id=str(msg.get("message_id", "")),
            text=text,
            raw=update,
        )
        if text.startswith("/"):
            cmd = text[1:].split()[0].split("@")[0].lower()
            if cmd in self._commands:
                await self._commands[cmd](ctx)
                return
        for rx, fn in self._messages:
            if rx is None or rx.search(text):
                await fn(ctx)

    async def start_polling(self, timeout: int = 25) -> None:
        offset: Optional[int | str] = None
        while True:
            updates = await self.client.get_updates(offset=offset, timeout=timeout)
            for upd in updates:
                offset = int(upd.update_id) + 1 if upd.update_id.isdigit() else upd.update_id
                await self.dispatch_update(upd.raw)
            if not updates:
                await asyncio.sleep(0.05)
