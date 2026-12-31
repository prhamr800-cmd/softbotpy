import { describe, expect, it } from "vitest";
import {
  SessionVault,
  SoftBotPyClient,
  TokenBucketRateLimiter,
  isValidOtp,
  maskSession,
  normalizePhone,
  resolveEndpoint,
} from "../src/index.js";

describe("@softbotpy/core", () => {
  it("resolves official endpoints for all 4 platforms", () => {
    expect(resolveEndpoint("telegram", "T", "getMe")).toBe("https://api.telegram.org/botT/getMe");
    expect(resolveEndpoint("bale", "B", "getMe")).toBe("https://tapi.bale.ai/botB/getMe");
    expect(resolveEndpoint("soroush", "S", "getMe")).toBe("https://bot.splus.ir/S/getMe");
    expect(resolveEndpoint("rubika", "R", "getMe")).toBe("https://botapi.rubika.ir/v3/R/getMe");
  });

  it("normalizes Iran phone numbers accurately", () => {
    expect(normalizePhone("09123456789", "rubika")).toBe("989123456789");
    expect(normalizePhone("09123456789", "telegram")).toBe("+989123456789");
  });

  it("validates otp codes and masks sessions", () => {
    expect(isValidOtp("48291")).toBe(true);
    expect(isValidOtp("12ab")).toBe(false);
    expect(maskSession("1BVtsOKwBu8qExample==")).toBe("1BVt...le==");
    expect(maskSession("tiny")).toBe("***");
  });

  it("seals and opens sessions with AES-256-GCM", () => {
    const vault = new SessionVault("test-secret-key");
    const raw = "1BVtsOKwBu8qExampleSessionToken";
    const sealed = vault.seal(raw);
    expect(sealed).not.toBe(raw);
    expect(vault.open(sealed)).toBe(raw);
  });

  it("blocks soroush phone otp and bot calls without token", async () => {
    const client = new SoftBotPyClient({ platform: "soroush", session: "soroush_saved_0123456789" });
    await expect(client.auth.sendCode({ phone: "09123456789" })).rejects.toThrow();
    await expect(client.getMe()).rejects.toThrow();
  });

  it("supports ultra preset with otp credentials", () => {
    const client = SoftBotPyClient.ultra({
      platform: "telegram",
      phone: "09123456789",
      apiId: 123456,
      apiHash: "0123456789abcdef0123456789abcdef",
    });
    expect(client.ultraMode).toBe(true);
  });

  it("throttles requests after burst is exhausted", () => {
    const rl = new TokenBucketRateLimiter(10, 2, 1000);
    expect(rl.tryAcquire(1, 1000).allowed).toBe(true);
    expect(rl.tryAcquire(1, 1000).allowed).toBe(true);
    expect(rl.tryAcquire(1, 1000)).toEqual({ allowed: false, waitMs: 100 });
  });
});
