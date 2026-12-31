from __future__ import annotations

from typing import Optional


class SoftBotPyError(Exception):
    def __init__(self, code: str, message: str, platform: str, retryable: bool = False, retry_after_ms: Optional[int] = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.platform = platform
        self.retryable = retryable
        self.retry_after_ms = retry_after_ms


class AuthError(SoftBotPyError):
    pass


class RateLimitError(SoftBotPyError):
    pass


class TimeoutError(SoftBotPyError):
    pass


class UnsupportedMethodError(SoftBotPyError):
    pass


def map_platform_error(platform: str, raw_code: str | int, retry_after_sec: Optional[float] = None) -> SoftBotPyError:
    key = str(raw_code).upper()
    if key in ("401", "UNAUTHORIZED", "INVALID_AUTH"):
        return AuthError("AUTH_INVALID", f"Authentication failed on {platform}. Check token or session.", platform, retryable=False)
    if key in ("429", "TOO_REQUESTS") or "FLOOD_WAIT" in key:
        wait_ms = int((retry_after_sec or 2.0) * 1000)
        return RateLimitError("RATE_LIMITED", f"Rate limit reached on {platform}.", platform, retryable=True, retry_after_ms=wait_ms)
    if key in ("504", "TIMEOUT", "ETIMEDOUT"):
        return TimeoutError("NETWORK_TIMEOUT", f"Upstream request timed out on {platform}.", platform, retryable=True, retry_after_ms=250)
    return SoftBotPyError("INVALID_INPUT", f"Upstream error ({key}) on {platform}.", platform, retryable=False)
