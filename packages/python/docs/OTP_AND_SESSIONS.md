# OTP Login & Encrypted Sessions

SoftBotPy supports both **Bot API** authentication and **phone-based OTP login** with reusable session strings.

## Installation

For full OTP support paired with maximum performance:

```bash
pip install "softbotpy[ultra]"
```

If you only need OTP without `orjson`, `msgspec`, or `uvloop`:

```bash
pip install "softbotpy[otp]"
```

## Telegram MTProto OTP

Telegram user-account login requires your `api_id` and 32-character hexadecimal `api_hash` from [my.telegram.org](https://my.telegram.org).

```python
import asyncio
from softbotpy import AsyncSoftBotPyClient, SessionVault

async def main() -> None:
    vault = SessionVault.from_env("SOFTBOTPY_SESSION_KEY")
    async with AsyncSoftBotPyClient.ultra(
        "telegram",
        phone="+989123456789",
        api_id=123456,
        api_hash="0123456789abcdef0123456789abcdef",
        session_vault=vault,
        proxy_url="socks5://127.0.0.1:1080",  # optional
    ) as client:
        challenge = await client.auth.send_code()
        code = input("Telegram code: ").strip()
        try:
            session = await client.auth.sign_in(
                challenge_id=challenge.challenge_id,
                code=code,
            )
        except Exception as err:
            if "2fa password" in str(err).lower():
                pw = input("2FA password: ")
                session = await client.auth.sign_in(
                    challenge_id=challenge.challenge_id,
                    code=code,
                    password=pw,
                )
            else:
                raise

        saved = client.auth.save_session("sessions/tg.sess", session)
        print(f"Saved encrypted session {session.masked_id} -> {saved}")

asyncio.run(main())
```

### Why `cryptg` Matters

MTProto encrypts every packet with AES-IGE. When `softbotpy[ultra]` or `softbotpy[otp]` is installed, `cryptg` accelerates AES-IGE in C, drastically lowering CPU usage and improving latency during media and update bursts.

## Rubika Client API v5 OTP

Rubika uses encrypted JSON envelopes (AES-256-CBC + PKCS7 padding) with a key derived from a temporary 32-character lowercase auth key via `_ops.derive_rubika_secret`.

```python
async with AsyncSoftBotPyClient.ultra(
    "rubika",
    phone="09123456789",
    session_vault=vault,
) as client:
    ch = await client.auth.send_code()
    code = input("Rubika SMS code: ").strip()
    sess = await client.auth.sign_in(challenge_id=ch.challenge_id, code=code)
    client.auth.save_session("sessions/rubika.sess", sess)
```

## Bale & Soroush+

- **Bale**: Dispatches OTP requests to `{base_url}/auth/sendCode` and `{base_url}/auth/signIn`. Override `base_url` when connecting through a custom auth gateway.
- **Soroush+**: Does not expose a public phone OTP flow. Calling `client.auth.send_code()` immediately raises a deterministic `AuthError`.

## Encrypted `SessionVault`

`SessionVault` derives a 256-bit key using SHA-256 from your secret passphrase and seals payloads with **AES-256-GCM** (random 96-bit nonce per encryption):

- `vault.seal(plaintext)` -> URL-safe Base64 ciphertext string
- `vault.open(sealed)` -> original session string
- `vault.save_file(path, plaintext)` -> writes file and attempts `chmod 0o600` on POSIX
- `vault.load_file(path)` -> reads and decrypts

## Sync Usage

`SoftBotPyClient.ultra(...)` exposes a synchronous proxy on `client.auth`:

```python
from softbotpy import SoftBotPyClient

with SoftBotPyClient.ultra("rubika", phone="09123456789") as client:
    ch = client.auth.send_code()
    sess = client.auth.sign_in(ch.challenge_id, input("Code: ").strip())
    print(sess.masked_id)
```
