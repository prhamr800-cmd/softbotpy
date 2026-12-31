from __future__ import annotations

import secrets
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

from ._ops import (
    RUBIKA_API_URL,
    RUBIKA_CLIENT_META,
    derive_rubika_secret,
    is_valid_otp,
    json_dumps,
    json_loads,
    make_tmp_auth,
    normalize_phone,
    parse_proxy,
    rubika_decrypt,
    rubika_encrypt,
)
from .auth import AuthChallenge, SessionHandle
from .errors import AuthError

if TYPE_CHECKING:
    from .client import AsyncSoftBotPyClient


class SessionAuth:
    def __init__(self, client: "AsyncSoftBotPyClient") -> None:
        self._client = client
        self._challenges: dict[str, AuthChallenge] = {}
        self._tg: Any = None
        self._last_session: str = client.session or ""

    async def close(self) -> None:
        if self._tg is not None:
            try:
                await self._tg.disconnect()
            except Exception:
                pass
            self._tg = None

    def export_session(self) -> str:
        if self._tg is not None and hasattr(self._tg, "session"):
            self._last_session = self._tg.session.save()
        if not self._last_session:
            raise AuthError("AUTH_INVALID", "no active session to export", self._client.platform)
        if self._client.session_vault is not None:
            return self._client.session_vault.seal(self._last_session)
        return self._last_session

    def save_session(self, path: str | Path, handle: Optional[SessionHandle] = None) -> Path:
        raw = handle.session_token if handle else self.export_session()
        vault = self._client.session_vault
        if vault is not None and not (handle and handle.encrypted):
            return vault.save_file(path, raw)
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(raw, encoding="utf-8")
        return target

    def load_session(self, path: str | Path) -> SessionHandle:
        vault = self._client.session_vault
        if vault is not None:
            token = vault.load_file(path)
        else:
            token = Path(path).read_text(encoding="utf-8").strip()
        self._last_session = token
        self._client.session = token
        return SessionHandle(platform=self._client.platform, session_token=token, encrypted=vault is not None)

    async def _ensure_telegram(self) -> Any:
        if self._tg is not None:
            return self._tg
        try:
            from telethon import TelegramClient  # type: ignore
            from telethon.sessions import StringSession  # type: ignore
        except ImportError as exc:
            raise AuthError("AUTH_INVALID", "install softbotpy[otp] for telegram otp/session login", "telegram") from exc

        api_id = self._client.api_id
        api_hash = self._client.api_hash
        if not api_id or not api_hash:
            raise AuthError("AUTH_INVALID", "telegram otp requires api_id and api_hash", "telegram")

        raw_sess = self._last_session
        if raw_sess and self._client.session_vault is not None:
            try:
                raw_sess = self._client.session_vault.open(raw_sess)
            except Exception:
                pass
        proxy = parse_proxy(self._client.proxy_url)
        tg = TelegramClient(StringSession(raw_sess), api_id, api_hash, proxy=proxy)
        await tg.connect()
        self._tg = tg
        return tg

    async def send_code(self, phone: Optional[str] = None) -> AuthChallenge:
        plat = self._client.platform
        target = normalize_phone(phone or self._client.phone or "", plat)
        if not target:
            raise AuthError("AUTH_INVALID", "phone number required", plat)

        if plat == "soroush":
            raise AuthError("AUTH_INVALID", "soroush+ has no phone otp flow", plat)

        if plat == "telegram":
            tg = await self._ensure_telegram()
            sent = await tg.send_code_request(target)
            cid = f"tg_{secrets.token_hex(8)}"
            ch = AuthChallenge(
                platform=plat,
                challenge_id=cid,
                normalized_phone=target,
                phone_code_hash=sent.phone_code_hash,
            )
            self._challenges[cid] = ch
            return ch

        if plat == "rubika":
            tmp_auth = make_tmp_auth()
            secret = derive_rubika_secret(tmp_auth)
            body = {
                "api_version": "5",
                "tmp_session": tmp_auth,
                "data_enc": rubika_encrypt(
                    secret,
                    {
                        "method": "sendCode",
                        "input": {"phone_number": target, "send_type": "SMS"},
                        "client": RUBIKA_CLIENT_META,
                    },
                ),
            }
            resp = await self._client._http.post(
                self._client.base_url or RUBIKA_API_URL,
                content=json_dumps(body),
                headers=self._client._headers,
            )
            resp.raise_for_status()
            parsed = json_loads(resp.content)
            data = rubika_decrypt(secret, parsed["data_enc"]) if "data_enc" in parsed else parsed
            code_hash = str(data.get("data", {}).get("phone_code_hash", ""))
            if not code_hash:
                raise AuthError("AUTH_INVALID", f"rubika sendCode rejected: {data}", "rubika")
            cid = f"rb_{secrets.token_hex(8)}"
            ch = AuthChallenge(
                platform=plat,
                challenge_id=cid,
                normalized_phone=target,
                phone_code_hash=code_hash,
                meta={"tmp_auth": tmp_auth},
            )
            self._challenges[cid] = ch
            return ch

        base = (self._client.base_url or "https://tapi.bale.ai").rstrip("/")
        resp = await self._client._http.post(
            f"{base}/auth/sendCode",
            content=json_dumps({"phone": target}),
            headers=self._client._headers,
        )
        resp.raise_for_status()
        data = json_loads(resp.content)
        cid = f"bl_{secrets.token_hex(8)}"
        ch = AuthChallenge(
            platform=plat,
            challenge_id=cid,
            normalized_phone=target,
            phone_code_hash=str(data.get("phone_code_hash", data.get("transaction_hash", ""))),
            meta=data,
        )
        self._challenges[cid] = ch
        return ch

    async def sign_in(
        self,
        *,
        challenge_id: str,
        code: str,
        password: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> SessionHandle:
        clean_code = code.strip()
        if not is_valid_otp(clean_code):
            raise AuthError("AUTH_INVALID", "otp code must be 4 to 8 digits", self._client.platform)

        ch = self._challenges.get(challenge_id)
        if ch is None:
            raise AuthError("AUTH_INVALID", "unknown or expired challenge_id", self._client.platform)

        target_phone = normalize_phone(phone or ch.normalized_phone, ch.platform)

        if ch.platform == "telegram":
            from telethon.errors import SessionPasswordNeededError  # type: ignore

            tg = await self._ensure_telegram()
            try:
                user = await tg.sign_in(
                    phone=target_phone,
                    code=clean_code,
                    phone_code_hash=ch.phone_code_hash,
                )
            except SessionPasswordNeededError:
                if not password:
                    raise AuthError("AUTH_INVALID", "2fa password required for this account", "telegram")
                user = await tg.sign_in(password=password)
            raw_sess = tg.session.save()
            self._last_session = raw_sess
            self._client.session = raw_sess
            self._challenges.pop(challenge_id, None)
            sealed = self._client.session_vault.seal(raw_sess) if self._client.session_vault else raw_sess
            return SessionHandle(
                platform="telegram",
                session_token=sealed,
                encrypted=self._client.session_vault is not None,
                user_id=str(getattr(user, "id", "")),
                phone=target_phone,
            )

        if ch.platform == "rubika":
            tmp_auth = ch.meta["tmp_auth"]
            secret = derive_rubika_secret(tmp_auth)
            inp: dict[str, Any] = {
                "phone_number": target_phone,
                "phone_code_hash": ch.phone_code_hash,
                "phone_code": clean_code,
            }
            body = {
                "api_version": "5",
                "tmp_session": tmp_auth,
                "data_enc": rubika_encrypt(
                    secret,
                    {
                        "method": "signIn",
                        "input": inp,
                        "client": RUBIKA_CLIENT_META,
                    },
                ),
            }
            resp = await self._client._http.post(
                self._client.base_url or RUBIKA_API_URL,
                content=json_dumps(body),
                headers=self._client._headers,
            )
            resp.raise_for_status()
            parsed = json_loads(resp.content)
            data = rubika_decrypt(secret, parsed["data_enc"]) if "data_enc" in parsed else parsed
            payload = data.get("data", {})
            auth_key = payload.get("auth") or payload.get("auth_key")
            if not auth_key:
                raise AuthError("AUTH_INVALID", f"rubika signIn rejected: {data}", "rubika")
            sess_json = json_dumps(
                {
                    "auth": auth_key,
                    "phone": target_phone,
                    "user_guid": payload.get("user", {}).get("user_guid", ""),
                    "created_at": int(time.time()),
                }
            ).decode("utf-8")
            self._last_session = sess_json
            self._client.session = sess_json
            self._client.auth_key = str(auth_key)
            self._challenges.pop(challenge_id, None)
            sealed = self._client.session_vault.seal(sess_json) if self._client.session_vault else sess_json
            return SessionHandle(
                platform="rubika",
                session_token=sealed,
                encrypted=self._client.session_vault is not None,
                user_id=str(payload.get("user", {}).get("user_guid", "")),
                phone=target_phone,
            )

        base = (self._client.base_url or "https://tapi.bale.ai").rstrip("/")
        resp = await self._client._http.post(
            f"{base}/auth/signIn",
            content=json_dumps(
                {
                    "phone": target_phone,
                    "phone_code_hash": ch.phone_code_hash,
                    "code": clean_code,
                    "password": password,
                }
            ),
            headers=self._client._headers,
        )
        resp.raise_for_status()
        data = json_loads(resp.content)
        raw_sess = str(data.get("session") or data.get("token") or "")
        if not raw_sess:
            raise AuthError("AUTH_INVALID", "bale signIn returned empty session", "bale")
        self._last_session = raw_sess
        self._client.session = raw_sess
        self._challenges.pop(challenge_id, None)
        sealed = self._client.session_vault.seal(raw_sess) if self._client.session_vault else raw_sess
        return SessionHandle(
            platform="bale",
            session_token=sealed,
            encrypted=self._client.session_vault is not None,
            phone=target_phone,
        )
