import type { QueuedMessage } from "./queue.js";
import { CircuitBreaker, type BreakerState } from "./resilience.js";
import { DoHResolver, OfflineOutboxQueue, type TransportEndpoint, type TransportMode } from "./transport.js";

export type AntiFilterErrorKind =
  | "DNS_BLOCKED"
  | "TLS_RESET"
  | "CONNECT_TIMEOUT"
  | "RATE_LIMITED"
  | "AUTH_INVALID"
  | "UNKNOWN";

export interface AntiFilterRoute extends TransportEndpoint {
  proxyUrl?: string;
}

export interface AntiFilterRouteStats {
  routeId: string;
  mode: TransportMode;
  state: BreakerState;
  ewmaLatencyMs: number;
  successes: number;
  failures: number;
  lastErrorKind?: AntiFilterErrorKind;
}

export function classifyTransportError(err: unknown): AntiFilterErrorKind {
  const msg = (err instanceof Error ? err.message : String(err)).toLowerCase();
  if (msg.includes("401") || msg.includes("unauthorized") || msg.includes("invalid token")) return "AUTH_INVALID";
  if (msg.includes("429") || msg.includes("flood_wait") || msg.includes("too many requests")) return "RATE_LIMITED";
  if (msg.includes("enotfound") || msg.includes("dns") || msg.includes("getaddrinfo")) return "DNS_BLOCKED";
  if (msg.includes("econnreset") || msg.includes("tls") || msg.includes("ssl") || msg.includes("reset")) return "TLS_RESET";
  if (msg.includes("timeout") || msg.includes("etimedout") || msg.includes("abort")) return "CONNECT_TIMEOUT";
  return "UNKNOWN";
}

export class SoftBotPyAntiFilter {
  private readonly routes: AntiFilterRoute[];
  private readonly breakers = new Map<string, CircuitBreaker>();
  private readonly stats = new Map<string, AntiFilterRouteStats>();
  public readonly doh = new DoHResolver();
  public readonly outbox = new OfflineOutboxQueue();

  constructor(
    routes: AntiFilterRoute[],
    options: { failureThreshold?: number; recoveryTimeoutMs?: number } = {}
  ) {
    const threshold = options.failureThreshold ?? 2;
    const recoveryMs = options.recoveryTimeoutMs ?? 15_000;
    this.routes = [...routes].sort((a, b) => a.priority - b.priority);
    for (const r of this.routes) {
      this.breakers.set(r.id, new CircuitBreaker(threshold, recoveryMs));
      this.stats.set(r.id, {
        routeId: r.id,
        mode: r.mode,
        state: "CLOSED",
        ewmaLatencyMs: 0,
        successes: 0,
        failures: 0,
      });
    }
  }

  static forTelegram(config: {
    relayUrls?: string[];
    proxyUrls?: string[];
    enableDomesticFallback?: boolean;
    failureThreshold?: number;
    recoveryTimeoutMs?: number;
  } = {}): SoftBotPyAntiFilter {
    const routes: AntiFilterRoute[] = [];
    let p = 1;
    for (const relay of config.relayUrls ?? []) {
      const clean = relay.trim().replace(/\/+$/, "");
      if (clean) {
        routes.push({
          id: `tg-relay-${p}`,
          mode: "relay_proxy",
          platform: "telegram",
          baseUrl: clean,
          priority: p++,
          label: `Relay #${p - 1}`,
        });
      }
    }
    for (const proxy of config.proxyUrls ?? []) {
      const clean = proxy.trim();
      if (clean) {
        routes.push({
          id: `tg-proxy-${p}`,
          mode: "relay_proxy",
          platform: "telegram",
          baseUrl: "https://api.telegram.org",
          proxyUrl: clean,
          priority: p++,
          label: `Proxy #${p - 1}`,
        });
      }
    }
    routes.push({
      id: "tg-doh",
      mode: "doh_direct",
      platform: "telegram",
      baseUrl: "https://api.telegram.org",
      priority: p++,
      label: "Telegram DoH",
    });
    routes.push({
      id: "tg-direct",
      mode: "direct",
      platform: "telegram",
      baseUrl: "https://api.telegram.org",
      priority: p++,
      label: "Telegram Direct",
    });
    if (config.enableDomesticFallback !== false) {
      routes.push(
        { id: "fb-bale", mode: "domestic_fallback", platform: "bale", baseUrl: "https://tapi.bale.ai", priority: 100, label: "Bale Fallback" },
        { id: "fb-soroush", mode: "domestic_fallback", platform: "soroush", baseUrl: "https://bot.splus.ir", priority: 101, label: "Soroush+ Fallback" },
        { id: "fb-rubika", mode: "domestic_fallback", platform: "rubika", baseUrl: "https://botapi.rubika.ir", priority: 102, label: "Rubika Fallback" }
      );
    }
    return new SoftBotPyAntiFilter(routes, {
      failureThreshold: config.failureThreshold,
      recoveryTimeoutMs: config.recoveryTimeoutMs,
    });
  }

  selectBestRoute(nowMs = Date.now(), allowDomesticFallback = true): AntiFilterRoute | null {
    const healthy = this.routes.filter((r) => {
      if (!allowDomesticFallback && r.mode === "domestic_fallback") return false;
      return this.breakers.get(r.id)?.canExecute(nowMs) ?? false;
    });
    if (healthy.length === 0) return null;
    const external = healthy.filter((r) => r.mode !== "domestic_fallback");
    const pool = external.length > 0 ? external : healthy;
    pool.sort((a, b) => {
      const sa = this.stats.get(a.id)!;
      const sb = this.stats.get(b.id)!;
      return (sa.ewmaLatencyMs || a.priority * 25) - (sb.ewmaLatencyMs || b.priority * 25);
    });
    return pool[0];
  }

  recordSuccess(routeId: string, latencyMs: number): void {
    const breaker = this.breakers.get(routeId);
    const st = this.stats.get(routeId);
    if (breaker) breaker.recordSuccess();
    if (st) {
      st.state = "CLOSED";
      st.successes++;
      st.ewmaLatencyMs = st.ewmaLatencyMs === 0 ? latencyMs : Math.round(st.ewmaLatencyMs * 0.7 + latencyMs * 0.3);
    }
  }

  recordFailure(routeId: string, err: unknown, nowMs = Date.now()): AntiFilterErrorKind {
    const kind = classifyTransportError(err);
    const breaker = this.breakers.get(routeId);
    const st = this.stats.get(routeId);
    if (kind !== "AUTH_INVALID" && breaker) breaker.recordFailure(nowMs);
    if (st) {
      st.failures++;
      st.lastErrorKind = kind;
      st.state = breaker?.state ?? "CLOSED";
    }
    return kind;
  }

  getRouteStats(): AntiFilterRouteStats[] {
    return this.routes.map((r) => ({ ...this.stats.get(r.id)! }));
  }

  async execute<T>(
    executor: (route: AntiFilterRoute) => Promise<T>,
    options: { allowDomesticFallback?: boolean; fallbackMessage?: QueuedMessage } = {}
  ): Promise<{ route: AntiFilterRoute; result: T }> {
    const tried = new Set<string>();
    let lastError: unknown;

    while (tried.size < this.routes.length) {
      const candidate = this.routes
        .filter((r) => {
          if (tried.has(r.id)) return false;
          if (options.allowDomesticFallback === false && r.mode === "domestic_fallback") return false;
          return this.breakers.get(r.id)?.canExecute() ?? false;
        })
        .sort((a, b) => {
          const aFb = a.mode === "domestic_fallback" ? 1 : 0;
          const bFb = b.mode === "domestic_fallback" ? 1 : 0;
          if (aFb !== bFb) return aFb - bFb;
          const sa = this.stats.get(a.id)!;
          const sb = this.stats.get(b.id)!;
          return (sa.ewmaLatencyMs || a.priority * 25) - (sb.ewmaLatencyMs || b.priority * 25);
        })[0];

      if (!candidate) break;
      tried.add(candidate.id);
      const t0 = performance.now();
      try {
        if (candidate.mode === "doh_direct") {
          await this.doh.resolveA("api.telegram.org");
        }
        const result = await executor(candidate);
        this.recordSuccess(candidate.id, Math.max(1, Math.round(performance.now() - t0)));
        return { route: candidate, result };
      } catch (err) {
        const kind = this.recordFailure(candidate.id, err);
        lastError = err;
        if (kind === "AUTH_INVALID") throw err;
      }
    }

    if (options.fallbackMessage) this.outbox.buffer(options.fallbackMessage);
    throw new Error(`ALL_ANTI_FILTER_ROUTES_EXHAUSTED: ${String(lastError ?? "no healthy route")}`);
  }
}
