export type PlatformId = "telegram" | "bale" | "soroush" | "rubika";

export interface RateLimitOptions {
  rps?: number;
  burst?: number;
  enabled?: boolean;
}

export interface AuthChallenge {
  platform: PlatformId;
  challengeId: string;
  normalizedPhone: string;
  phoneCodeHash?: string;
  meta?: Record<string, unknown>;
}

export interface SessionHandle {
  platform: PlatformId;
  sessionToken: string;
  maskedId: string;
  encrypted?: boolean;
  userId?: string;
  phone?: string;
}

export interface SoftBotPyClientOptions {
  platform: PlatformId;
  botToken?: string;
  phone?: string;
  apiId?: number;
  apiHash?: string;
  authKey?: string;
  privateKey?: string;
  session?: string;
  sessionVault?: { seal(plain: string): string; open(sealed: string): string };
  baseUrl?: string;
  timeoutMs?: number;
  maxRetries?: number;
  rateLimit?: RateLimitOptions;
}

export interface BotProfile {
  platform: PlatformId;
  id: string;
  username?: string;
  firstName?: string;
  raw: Record<string, unknown>;
}

export interface Message {
  platform: PlatformId;
  messageId: string;
  chatId: string;
  text?: string;
  raw: Record<string, unknown>;
}

export interface ChatInfo {
  platform: PlatformId;
  chatId: string;
  title?: string;
  username?: string;
  raw: Record<string, unknown>;
}
