import { SoftBotPyError } from "./errors.js";
import {
  BALE_TOKEN_RE,
  HEX32_RE,
  IRAN_98_RE,
  RUBIKA_AUTH_RE,
  TG_TOKEN_RE,
  isValidOtp,
  maskSession,
  normalizePhone,
} from "./ops.js";
import type { SoftBotPyClientOptions } from "./types.js";

export { isValidOtp, maskSession, normalizePhone };

export function validateCredentials(options: SoftBotPyClientOptions): void {
  const { platform, botToken, phone, apiId, apiHash, authKey, session } = options;
  if (botToken) {
    const token = botToken.trim();
    if (platform === "telegram" && !TG_TOKEN_RE.test(token)) {
      throw new SoftBotPyError("AUTH_INVALID", "bad telegram bot token", platform);
    }
    if (platform === "bale" && !BALE_TOKEN_RE.test(token)) {
      throw new SoftBotPyError("AUTH_INVALID", "bad bale bot token", platform);
    }
    if (platform === "soroush" && (token.length < 16 || /\s/.test(token))) {
      throw new SoftBotPyError("AUTH_INVALID", "bad soroush+ bot token", platform);
    }
    if (platform === "rubika" && (token.length < 20 || /\s/.test(token))) {
      throw new SoftBotPyError("AUTH_INVALID", "bad rubika bot token", platform);
    }
    return;
  }
  if (phone) {
    const norm = normalizePhone(phone, platform);
    if (platform === "soroush") throw new SoftBotPyError("AUTH_INVALID", "soroush+ has no phone otp flow", platform);
    if (platform === "rubika" && !IRAN_98_RE.test(norm)) {
      throw new SoftBotPyError("AUTH_INVALID", "rubika needs an iran mobile number", platform);
    }
    if (platform === "telegram" && (!apiId || !apiHash || !HEX32_RE.test(apiHash))) {
      throw new SoftBotPyError("AUTH_INVALID", "telegram otp needs apiId and 32-char apiHash", platform);
    }
    return;
  }
  if (platform === "rubika" && authKey) {
    if (!RUBIKA_AUTH_RE.test(authKey.trim())) {
      throw new SoftBotPyError("AUTH_INVALID", "rubika authKey must be 32 lowercase letters", platform);
    }
    return;
  }
  if (session && session.trim().length >= 16) return;
  throw new SoftBotPyError("AUTH_INVALID", `missing credentials for ${platform}`, platform);
}
