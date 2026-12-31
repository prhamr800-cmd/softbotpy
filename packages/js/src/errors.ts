import type { PlatformId } from "./types.js";

export class SoftBotPyError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly platform: PlatformId | "core",
    public readonly retryable = false,
    public readonly retryAfterMs?: number
  ) {
    super(message);
    this.name = "SoftBotPyError";
  }
}

export function mapPlatformError(platform: PlatformId, rawCode: string | number, retryAfterSec?: number): SoftBotPyError {
  const key = String(rawCode).toUpperCase();
  if (key === "401" || key === "UNAUTHORIZED" || key === "INVALID_AUTH") {
    return new SoftBotPyError("AUTH_INVALID", `Authentication failed on ${platform}`, platform, false);
  }
  if (key === "429" || key === "TOO_REQUESTS" || key.includes("FLOOD_WAIT")) {
    const waitMs = Math.ceil((retryAfterSec ?? 2) * 1000);
    return new SoftBotPyError("RATE_LIMITED", `Rate limit reached on ${platform}`, platform, true, waitMs);
  }
  if (key === "504" || key === "TIMEOUT" || key === "ETIMEDOUT") {
    return new SoftBotPyError("NETWORK_TIMEOUT", `Timeout on ${platform}`, platform, true, 250);
  }
  return new SoftBotPyError("INVALID_INPUT", `Upstream error (${key}) on ${platform}`, platform, false);
}
