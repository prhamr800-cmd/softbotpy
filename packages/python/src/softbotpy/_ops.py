from __future__ import annotations

import base64
import importlib.util
import re
import secrets
from typing import Any, Optional
from urllib.parse import urlparse

from .errors import AuthError
from .models import PlatformId

try:
    import softbotpy_native as _native  # type: ignore
except ImportError:
    _native = None

try:
    import orjson as _orjson

    _JSON_BACKEND = "orjson"

    def json_dumps(obj: Any) -> bytes:
        return _orjson.dumps(obj)

    def json_loads(raw: bytes) -> Any:
        return _orjson.loads(raw)
except ImportError:
    try:
        import msgspec.json as _msgspec_json

        _JSON_BACKEND = "msgspec"

        def json_dumps(obj: Any) -> bytes:
            return _msgspec_json.encode(obj)

        def json_loads(raw: bytes) -> Any:
            return _msgspec_json.decode(raw)
    except ImportError:
        import json as _stdlib_json

        _JSON_BACKEND = "json"

        def json_dumps(obj: Any) -> bytes:
            return _stdlib_json.dumps(obj, separators=(",", ":")).encode("utf-8")

        def json_loads(raw: bytes) -> Any:
            return _stdlib_json.loads(raw)

DEFAULT_HOSTS: dict[PlatformId, str] = {
    "telegram": "https://api.telegram.org",
    "bale": "https://tapi.bale.ai",
    "soroush": "https://bot.splus.ir",
    "rubika": "https://botapi.rubika.ir",
}

RUBIKA_API_URL = "https://messengerg2c4.iranlms.ir/"
RUBIKA_ZERO_IV = b"\x00" * 16
RUBIKA_CLIENT_META: dict[str, str] = {
    "app_name": "Main",
    "app_version": "4.4.6",
    "platform": "Web",
    "package": "web.rubika.ir",
    "lang_code": "fa",
}

TG_TOKEN_RE = re.compile(r"^\d{6,12}:[A-Za-z0-9_-]{30,}$")
BALE_TOKEN_RE = re.compile(r"^\d{6,12}:[A-Za-z0-9_-]{24,}$")
HEX32_RE = re.compile(r"^[a-fA-F0-9]{32}$")
RUBIKA_AUTH_RE = re.compile(r"^[a-z]{32}$")
IRAN_98_RE = re.compile(r"^989\d{9}$")
OTP_RE = re.compile(r"^\d{4,8}$")
NON_PHONE_RE = re.compile(r"[^\d+]")

_UVLOOP_INSTALLED = False


def enable_turbo_loop() -> bool:
    global _UVLOOP_INSTALLED
    if _UVLOOP_INSTALLED:
        return True
    try:
        import uvloop  # type: ignore

        uvloop.install()
        _UVLOOP_INSTALLED = True
        return True
    except ImportError:
        return False


def get_runtime_profile() -> dict[str, Any]:
    return {
        "json": _JSON_BACKEND,
        "event_loop": "uvloop" if _UVLOOP_INSTALLED or importlib.util.find_spec("uvloop") else "asyncio",
        "native_rust": _native is not None,
        "cryptg": importlib.util.find_spec("cryptg") is not None,
        "telethon": importlib.util.find_spec("telethon") is not None,
        "cryptography": importlib.util.find_spec("cryptography") is not None,
    }


def build_endpoint_prefix(platform: PlatformId, token: str, base_url: Optional[str] = None) -> str:
    base = (base_url or DEFAULT_HOSTS[platform]).rstrip("/")
    if platform in ("telegram", "bale"):
        return f"{base}/bot{token}/"
    if platform == "soroush":
        return f"{base}/{token}/"
    return f"{base}/v3/{token}/"


def resolve_endpoint(platform: PlatformId, token: str, method: str, base_url: Optional[str] = None) -> str:
    return build_endpoint_prefix(platform, token, base_url) + method


def mask_session(token: str) -> str:
    if _native is not None:
        return str(_native.mask_session(token))
    if len(token) <= 8:
        return "***"
    return f"{token[:4]}...{token[-4:]}"


def is_valid_otp(code: str) -> bool:
    clean = (code or "").strip()
    if _native is not None:
        return bool(_native.is_valid_otp(clean))
    return bool(OTP_RE.match(clean))


def normalize_phone(raw: str, platform: PlatformId) -> str:
    if _native is not None:
        return str(_native.normalize_phone(raw or "", platform))
    digits = NON_PHONE_RE.sub("", raw or "")
    if not digits:
        return ""
    if platform == "rubika":
        if digits.startswith("+98"):
            return digits[1:]
        if digits.startswith("09") and len(digits) == 11:
            return "98" + digits[1:]
        if digits.startswith("9") and len(digits) == 10:
            return "98" + digits
        return digits.lstrip("+")
    if digits.startswith("09") and len(digits) == 11:
        return "+98" + digits[1:]
    if digits.startswith("989") and len(digits) == 12:
        return "+" + digits
    return digits


def derive_rubika_secret(auth_key: str) -> str:
    if _native is not None:
        return str(_native.derive_rubika_secret(auth_key))
    clean = auth_key.strip().lower()
    if not RUBIKA_AUTH_RE.match(clean):
        raise ValueError("Rubika auth_key must be 32 lowercase ASCII letters")
    raw = clean[16:24] + clean[0:8] + clean[24:32] + clean[8:16]
    out: list[str] = []
    for ch in raw:
        code = ord(ch)
        if 48 <= code <= 57:
            out.append(chr(((code - 48 + 5) % 10) + 48))
        elif 97 <= code <= 122:
            out.append(chr(((code - 97 + 9) % 26) + 97))
        else:
            out.append(ch)
    return "".join(out)


def make_tmp_auth() -> str:
    return "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(32))


def parse_proxy(url: Optional[str]) -> Any:
    if not url:
        return None
    p = urlparse(url)
    if not p.hostname or not p.port:
        return None
    scheme = (p.scheme or "socks5").lower()
    ptype = "socks5" if scheme.startswith("socks") else "http"
    return (ptype, p.hostname, p.port, True, p.username, p.password)


def rubika_encrypt(key_str: str, payload: dict[str, Any]) -> str:
    try:
        from cryptography.hazmat.primitives import padding
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError as exc:
        raise AuthError("AUTH_INVALID", "install softbotpy[ultra] or softbotpy[otp] for rubika encryption", "rubika") from exc

    key = key_str.encode("utf-8")
    raw = json_dumps(payload)
    padder = padding.PKCS7(128).padder()
    padded = padder.update(raw) + padder.finalize()
    enc = Cipher(algorithms.AES(key), modes.CBC(RUBIKA_ZERO_IV)).encryptor()
    return base64.b64encode(enc.update(padded) + enc.finalize()).decode("ascii")


def rubika_decrypt(key_str: str, b64_data: str) -> dict[str, Any]:
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    key = key_str.encode("utf-8")
    dec = Cipher(algorithms.AES(key), modes.CBC(RUBIKA_ZERO_IV)).decryptor()
    padded = dec.update(base64.b64decode(b64_data)) + dec.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    raw = unpadder.update(padded) + unpadder.finalize()
    return json_loads(raw)
