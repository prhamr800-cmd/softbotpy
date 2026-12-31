from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

PlatformId = Literal["telegram", "bale", "soroush", "rubika"]
AuthMode = Literal["bot_token", "phone_otp", "session"]


class RateLimitConfig(BaseModel):
    rps: float = Field(default=20.0, gt=0)
    burst: int = Field(default=30, ge=1)
    enabled: bool = True


class BotProfile(BaseModel):
    platform: PlatformId
    id: str
    username: str | None = None
    first_name: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    platform: PlatformId
    message_id: str
    chat_id: str
    text: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class ChatInfo(BaseModel):
    platform: PlatformId
    chat_id: str
    title: str | None = None
    username: str | None = None
    chat_type: str = "private"
    raw: dict[str, Any] = Field(default_factory=dict)


class Update(BaseModel):
    platform: PlatformId
    update_id: str
    message: Message | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
