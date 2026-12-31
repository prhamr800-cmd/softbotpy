import { createCipheriv, createDecipheriv, randomBytes } from "node:crypto";
import type { PlatformId } from "./types.js";

export const DEFAULT_HOSTS: Record<PlatformId, string> = {
  telegram: "https://api.telegram.org",
  bale: "https://tapi.bale.ai",
  soroush: "https://bot.splus.ir",
  rubika: "https://botapi.rubika.ir",
};

export const JSON_HEADERS = { "Content-Type": "application/json", Accept: "application/json" } as const;
export const RUBIKA_API_URL = "https://messengerg2c4.iranlms.ir/";
export const RUBIKA_CLIENT_META = {
  app_name: "Main",
  app_version: "4.4.6",
  platform: "Web",
  package: "web.rubika.ir",
  lang_code: "fa",
} as const;

export const TG_TOKEN_RE = /^\d{6,12}:[A-Za-z0-9_-]{30,}$/;
export const BALE_TOKEN_RE = /^\d{6,12}:[A-Za-z0-9_-]{24,}$/;
export const HEX32_RE = /^[a-fA-F0-9]{32}$/;
export const RUBIKA_AUTH_RE = /^[a-z]{32}$/;
export const IRAN_98_RE = /^989\d{9}$/;
export const OTP_RE = /^\d{4,8}$/;

const ZERO_IV = Buffer.alloc(16, 0);

export function getRuntimeProfile() {
  return {
    json: "native-v8",
    crypto: "node:crypto-openssl",
    centralOps: true,
    node: typeof process !== "undefined" ? process.version : "edge",
  };
}

export function buildEndpointPrefix(platform: PlatformId, token: string, baseUrl?: string): string {
  const base = (baseUrl ?? DEFAULT_HOSTS[platform]).replace(/\/+$/, "");
  if (platform === "telegram" || platform === "bale") return `${base}/bot${token}/`;
  if (platform === "soroush") return `${base}/${token}/`;
  return `${base}/v3/${token}/`;
}

export function resolveEndpoint(platform: PlatformId, token: string, method: string, baseUrl?: string): string {
  return buildEndpointPrefix(platform, token, baseUrl) + method;
}

export function maskSession(token: string): string {
  return token.length <= 8 ? "***" : `${token.slice(0, 4)}...${token.slice(-4)}`;
}

export function isValidOtp(code: string): boolean {
  return OTP_RE.test((code ?? "").trim());
}

export function normalizePhone(raw: string, platform: PlatformId): string {
  const digits = (raw ?? "").replace(/[^\d+]/g, "");
  if (!digits) return "";
  if (platform === "rubika") {
    if (digits.startsWith("+98")) return digits.slice(1);
    if (digits.startsWith("09") && digits.length === 11) return "98" + digits.slice(1);
    if (digits.startsWith("9") && digits.length === 10) return "98" + digits;
    return digits.replace(/^\+/, "");
  }
  if (digits.startsWith("09") && digits.length === 11) return "+98" + digits.slice(1);
  if (digits.startsWith("989") && digits.length === 12) return "+" + digits;
  return digits;
}

export function deriveRubikaSecret(authKey: string): string {
  const clean = authKey.trim().toLowerCase();
  if (!RUBIKA_AUTH_RE.test(clean)) {
    throw new Error("Rubika authKey must be 32 lowercase ASCII letters");
  }
  const raw = clean.slice(16, 24) + clean.slice(0, 8) + clean.slice(24, 32) + clean.slice(8, 16);
  let out = "";
  for (let i = 0; i < raw.length; i++) {
    const code = raw.charCodeAt(i);
    if (code >= 48 && code <= 57) out += String.fromCharCode(((code - 48 + 5) % 10) + 48);
    else if (code >= 97 && code <= 122) out += String.fromCharCode(((code - 97 + 9) % 26) + 97);
    else out += raw[i];
  }
  return out;
}

export function makeTmpAuth(): string {
  const bytes = randomBytes(32);
  let out = "";
  for (let i = 0; i < 32; i++) out += String.fromCharCode(97 + (bytes[i] % 26));
  return out;
}

export function rubikaEncrypt(keyStr: string, payload: Record<string, unknown>): string {
  const cipher = createCipheriv("aes-256-cbc", Buffer.from(keyStr, "utf8"), ZERO_IV);
  const raw = Buffer.from(JSON.stringify(payload), "utf8");
  return Buffer.concat([cipher.update(raw), cipher.final()]).toString("base64");
}

export function rubikaDecrypt(keyStr: string, b64: string): Record<string, unknown> {
  const decipher = createDecipheriv("aes-256-cbc", Buffer.from(keyStr, "utf8"), ZERO_IV);
  const raw = Buffer.concat([decipher.update(Buffer.from(b64, "base64")), decipher.final()]);
  return JSON.parse(raw.toString("utf8")) as Record<string, unknown>;
}
