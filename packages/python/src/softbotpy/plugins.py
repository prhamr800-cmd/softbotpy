from __future__ import annotations

import uuid
from typing import Any, Awaitable, Callable, Protocol


class PlatformAdapter(Protocol):
    name: str
    def build_prefix(self, token: str, base_url: str | None = None) -> str: ...
    async def request(self, method: str, payload: dict[str, Any]) -> dict[str, Any]: ...


class PluginBase:
    """Subclass this to hook into every outbound/inbound SoftBotPy call."""

    name: str = "custom-plugin"

    def trace_id(self) -> str:
        return uuid.uuid4().hex[:12]

    async def before_call(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        return payload

    async def after_call(self, method: str, result: dict[str, Any]) -> dict[str, Any]:
        return result


_CUSTOM_ADAPTERS: dict[str, PlatformAdapter] = {}


def register_adapter(name: str, adapter: PlatformAdapter) -> None:
    """Register any third-party or enterprise messenger adapter dynamically."""
    _CUSTOM_ADAPTERS[name.strip().lower()] = adapter


def get_adapter(name: str) -> PlatformAdapter | None:
    return _CUSTOM_ADAPTERS.get(name.strip().lower())


def compose_middleware(
    handler: Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]],
    plugins: list[PluginBase],
) -> Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]:
    async def runner(method: str, payload: dict[str, Any]) -> dict[str, Any]:
        current = dict(payload)
        for p in plugins:
            current = await p.before_call(method, current)
        result = await handler(method, current)
        for p in reversed(plugins):
            result = await p.after_call(method, result)
        return result

    return runner
