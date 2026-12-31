from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from ._ops import (
    BALE_TOKEN_RE,
    HEX32_RE,
    IRAN_98_RE,
    RUBIKA_AUTH_RE,
    TG_TOKEN_RE,
    is_valid_otp,
    mask_session,
    normalize_phone,
)
from .errors import AuthError
from .models import PlatformId


@dataclass(slots=True)
class AuthChallenge:
    platform: PlatformId
    challenge_id: str
    normalized_phone: str
    phone_code_hash: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class SessionHandle:
    platform: PlatformId
    session_token: str
    encrypted: bool = False
    user_id: str | None = None
    phone: str | None = None

    @property
    def masked_id(self) -> str:
        return mask_session(self.session_token)


def validate_credentials(
    platform: PlatformId,
    *,
    bot_token: Optional[str] = None,
    phone: Optional[str] = None,
    api_id: Optional[int] = None,
    api_hash: Optional[str] = None,
    auth_key: Optional[str] = None,
    session: Optional[str] = None,
) -> None:
    if bot_token:
        token = bot_token.strip()
        if platform == "telegram" and not TG_TOKEN_RE.match(token):
            raise AuthError("AUTH_INVALID", "bad telegram bot token", platform)
        if platform == "bale" and not BALE_TOKEN_RE.match(token):
            raise AuthError("AUTH_INVALID", "bad bale bot token", platform)
        if platform == "soroush" and (len(token) < 16 or " " in token):
            raise AuthError("AUTH_INVALID", "bad soroush+ bot token", platform)
        if platform == "rubika" and (len(token) < 20 or " " in token):
            raise AuthError("AUTH_INVALID", "bad rubika bot token", platform)
        return

    if phone:
        norm = normalize_phone(phone, platform)
        if platform == "soroush":
            raise AuthError("AUTH_INVALID", "soroush+ has no phone otp flow", platform)
        if platform == "rubika" and not IRAN_98_RE.match(norm):
            raise AuthError("AUTH_INVALID", "rubika needs an iran mobile number", platform)
        if platform == "telegram" and (not api_id or not api_hash or not HEX32_RE.match(api_hash)):
            raise AuthError("AUTH_INVALID", "telegram otp needs api_id and 32-char api_hash", platform)
        return

    if platform == "rubika" and auth_key:
        if not RUBIKA_AUTH_RE.match(auth_key.strip()):
            raise AuthError("AUTH_INVALID", "rubika auth_key must be 32 lowercase letters", platform)
        return

    if session and len(session.strip()) >= 16:
        return

    raise AuthError("AUTH_INVALID", f"missing credentials for {platform}", platform)


class SessionVault:
    __slots__ = ("_key",)

    def __init__(self, secret: str) -> None:
        self._key = hashlib.sha256(secret.encode("utf-8")).digest()

    @classmethod
    def from_env(cls, env_var: str = "SOFTBOTPY_SESSION_KEY") -> "SessionVault":
        secret = os.environ.get(env_var)
        if not secret:
            raise AuthError("AUTH_INVALID", f"{env_var} is not set", "core")
        return cls(secret)

    def seal(self, plaintext: str) -> str:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        nonce = os.urandom(12)
        ct = AESGCM(self._key).encrypt(nonce, plaintext.encode("utf-8"), None)
        return base64.urlsafe_b64encode(nonce + ct).decode("ascii")

    def open(self, sealed: str) -> str:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        blob = base64.urlsafe_b64decode(sealed.encode("ascii"))
        nonce, ct = blob[:12], blob[12:]
        return AESGCM(self._key).decrypt(nonce, ct, None).decode("utf-8")

    def save_file(self, path: str | Path, plaintext: str) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.seal(plaintext), encoding="utf-8")
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        return target

    def load_file(self, path: str | Path) -> str:
        return self.open(Path(path).read_text(encoding="utf-8").strip())
