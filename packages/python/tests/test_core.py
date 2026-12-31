import pytest

from softbotpy import (
    AsyncSoftBotPyClient,
    AuthError,
    SessionHandle,
    TokenBucketRateLimiter,
    derive_rubika_secret,
    get_runtime_profile,
    is_valid_otp,
    mask_session,
    normalize_phone,
    validate_credentials,
)
from softbotpy.client import resolve_endpoint


def test_telegram_token_validation():
    validate_credentials("telegram", bot_token="1234567890:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw")
    with pytest.raises(AuthError):
        validate_credentials("telegram", bot_token="invalid")


def test_rubika_phone_normalization():
    assert normalize_phone("09123456789", "rubika") == "989123456789"
    assert normalize_phone("+989123456789", "rubika") == "989123456789"
    assert normalize_phone("09123456789", "telegram") == "+989123456789"


def test_otp_and_session_helpers():
    assert is_valid_otp("12345") is True
    assert is_valid_otp("12a45") is False
    handle = SessionHandle(platform="telegram", session_token="1BVtsOKwBu8qExampleSession==")
    assert handle.masked_id == "1BVt...on=="
    assert mask_session("short") == "***"


def test_ultra_mode_and_runtime_profile():
    profile = get_runtime_profile()
    assert profile["json"] in ("orjson", "msgspec", "json")
    client = AsyncSoftBotPyClient.ultra(
        "telegram",
        phone="+989123456789",
        api_id=123456,
        api_hash="0123456789abcdef0123456789abcdef",
    )
    assert client.ultra_mode is True


@pytest.mark.asyncio
async def test_session_only_client_blocks_soroush_otp_and_bot_calls():
    client = AsyncSoftBotPyClient(platform="soroush", session="soroush_saved_session_012345")
    with pytest.raises(AuthError):
        await client.auth.send_code("+989123456789")
    with pytest.raises(AuthError):
        await client.get_me()
    await client.close()


def test_endpoint_resolution():
    assert resolve_endpoint("telegram", "T", "getMe") == "https://api.telegram.org/botT/getMe"
    assert resolve_endpoint("bale", "B", "getMe") == "https://tapi.bale.ai/botB/getMe"
    assert resolve_endpoint("soroush", "S", "getMe") == "https://bot.splus.ir/S/getMe"
    assert resolve_endpoint("rubika", "R", "getMe") == "https://botapi.rubika.ir/v3/R/getMe"


def test_token_bucket_rate_limiter():
    rl = TokenBucketRateLimiter(rate_per_second=10.0, burst=2)
    assert rl.try_acquire(1.0, now=10.0)[0] is True
    assert rl.try_acquire(1.0, now=10.0)[0] is True
    allowed, wait_sec = rl.try_acquire(1.0, now=10.0)
    assert allowed is False
    assert abs(wait_sec - 0.1) < 1e-6


def test_rubika_secret_derivation():
    key = "abcdefghijklmnopqrstuvwxyzabcdef"
    derived = derive_rubika_secret(key)
    assert len(derived) == 32
    assert derived == derive_rubika_secret(key)
