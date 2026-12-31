import { validateCredentials } from "./auth.js";
import { SoftBotPyError, mapPlatformError } from "./errors.js";
import { JSON_HEADERS, buildEndpointPrefix, resolveEndpoint } from "./ops.js";
import { SessionAuth } from "./otp.js";
import { TokenBucketRateLimiter } from "./rateLimiter.js";
import type { BotProfile, ChatInfo, Message, SoftBotPyClientOptions, PlatformId } from "./types.js";

export { buildEndpointPrefix, resolveEndpoint };

class FastTTLCache<V> {
  private readonly map = new Map<string, { value: V; exp: number }>();
  constructor(private readonly max = 1024, private readonly ttlMs = 30_000) {}

  get(key: string): V | undefined {
    const entry = this.map.get(key);
    if (!entry) return undefined;
    if (Date.now() > entry.exp) {
      this.map.delete(key);
      return undefined;
    }
    return entry.value;
  }

  set(key: string, value: V): void {
    if (this.map.size >= this.max && !this.map.has(key)) {
      const oldest = this.map.keys().next().value;
      if (oldest !== undefined) this.map.delete(oldest);
    }
    this.map.set(key, { value, exp: Date.now() + this.ttlMs });
  }
}

export class SoftBotPyClient {
  public readonly platform: PlatformId;
  public readonly options: SoftBotPyClientOptions;
  public readonly auth: SessionAuth;
  public readonly ultraMode: boolean;
  private readonly endpointPrefix: string;
  private readonly timeoutMs: number;
  private readonly maxRetries: number;
  private readonly limiter: TokenBucketRateLimiter;
  private readonly rlEnabled: boolean;
  private readonly chatCache: FastTTLCache<ChatInfo>;
  private meCache?: { value: BotProfile; exp: number };
  private readonly cacheTtlMs: number;

  constructor(options: SoftBotPyClientOptions & { cacheTtlMs?: number; cacheSize?: number; ultraMode?: boolean }) {
    validateCredentials(options);
    this.platform = options.platform;
    this.options = options;
    this.ultraMode = Boolean(options.ultraMode);
    this.endpointPrefix = options.botToken
      ? buildEndpointPrefix(options.platform, options.botToken, options.baseUrl)
      : "";
    this.timeoutMs = options.timeoutMs ?? (this.ultraMode ? 15_000 : 20_000);
    this.maxRetries = options.maxRetries ?? 3;
    this.rlEnabled = options.rateLimit?.enabled ?? true;
    this.cacheTtlMs = options.cacheTtlMs ?? (this.ultraMode ? 60_000 : 30_000);
    this.chatCache = new FastTTLCache<ChatInfo>(options.cacheSize ?? (this.ultraMode ? 4096 : 1024), this.cacheTtlMs);
    this.limiter = new TokenBucketRateLimiter(options.rateLimit?.rps ?? 20, options.rateLimit?.burst ?? 30);
    this.auth = new SessionAuth(options);
  }

  static ultra(options: SoftBotPyClientOptions & { cacheTtlMs?: number; cacheSize?: number }): SoftBotPyClient {
    return new SoftBotPyClient({
      ...options,
      ultraMode: true,
      cacheTtlMs: options.cacheTtlMs ?? 60_000,
      cacheSize: options.cacheSize ?? 4096,
      timeoutMs: options.timeoutMs ?? 15_000,
    });
  }

  async close(): Promise<void> {
    await this.auth.close();
  }

  exportSession(): string {
    return this.auth.exportSession();
  }

  async call<T = Record<string, unknown>>(method: string, payload?: Record<string, unknown>): Promise<T> {
    if (!this.endpointPrefix) {
      throw new SoftBotPyError("AUTH_INVALID", "botToken required for Bot API calls; use client.auth for otp/session", this.platform);
    }
    const url = this.endpointPrefix + method;
    const body = payload ? JSON.stringify(payload) : "{}";
    for (let attempt = 0; ; attempt++) {
      if (this.rlEnabled) await this.limiter.acquire();
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), this.timeoutMs);
      try {
        const res = await fetch(url, {
          method: "POST",
          headers: JSON_HEADERS,
          body,
          signal: ctrl.signal,
        });
        if (res.ok) {
          const json = (await res.json()) as { result?: T } & T;
          return (json.result ?? json) as T;
        }
        const retryAfter = Number(res.headers.get("retry-after") || "0") || undefined;
        const err = mapPlatformError(this.platform, res.status, retryAfter);
        if (!err.retryable || attempt >= this.maxRetries) throw err;
        await new Promise((r) => setTimeout(r, err.retryAfterMs ?? 250 * 2 ** attempt));
      } finally {
        clearTimeout(timer);
      }
    }
  }

  async getMe(): Promise<BotProfile> {
    if (this.meCache && Date.now() < this.meCache.exp) return this.meCache.value;
    const data = await this.call<Record<string, unknown>>("getMe");
    const profile: BotProfile = {
      platform: this.platform,
      id: String(data.id ?? data.bot_id ?? ""),
      username: typeof data.username === "string" ? data.username : undefined,
      firstName: typeof data.first_name === "string" ? data.first_name : undefined,
      raw: data,
    };
    this.meCache = { value: profile, exp: Date.now() + this.cacheTtlMs };
    return profile;
  }

  async sendMessage(params: { chatId: string | number; text: string; parseMode?: string }): Promise<Message> {
    const body: Record<string, unknown> = { chat_id: String(params.chatId), text: params.text };
    if (params.parseMode && (this.platform === "telegram" || this.platform === "bale")) {
      body.parse_mode = params.parseMode;
    }
    const data = await this.call<Record<string, unknown>>("sendMessage", body);
    return {
      platform: this.platform,
      messageId: String(data.message_id ?? ""),
      chatId: String(params.chatId),
      text: params.text,
      raw: data,
    };
  }

  async sendBulkMessages(params: {
    chatIds: Array<string | number>;
    text: string;
    concurrency?: number;
    parseMode?: string;
  }): Promise<Message[]> {
    const workers = Math.max(1, Math.min(params.concurrency ?? 16, params.chatIds.length));
    const results = new Array<Message>(params.chatIds.length);
    let cursor = 0;
    const runWorker = async () => {
      while (cursor < params.chatIds.length) {
        const idx = cursor++;
        results[idx] = await this.sendMessage({
          chatId: params.chatIds[idx],
          text: params.text,
          parseMode: params.parseMode,
        });
      }
    };
    await Promise.all(Array.from({ length: workers }, () => runWorker()));
    return results;
  }

  async getChat(chatId: string | number): Promise<ChatInfo> {
    const key = String(chatId);
    const cached = this.chatCache.get(key);
    if (cached) return cached;
    const data = await this.call<Record<string, unknown>>("getChat", { chat_id: key });
    const info: ChatInfo = {
      platform: this.platform,
      chatId: String(data.id ?? key),
      title: typeof data.title === "string" ? data.title : undefined,
      username: typeof data.username === "string" ? data.username : undefined,
      raw: data,
    };
    this.chatCache.set(key, info);
    return info;
  }
}
