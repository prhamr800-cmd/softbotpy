import { PriorityMessageQueue, type QueuedMessage } from "./queue.js";
import { CircuitBreaker, type BreakerState } from "./resilience.js";
import type { PlatformId } from "./types.js";

export type TransportMode = "direct" | "doh_direct" | "relay_proxy" | "domestic_fallback";

export interface TransportEndpoint {
  id: string;
  mode: TransportMode;
  platform: PlatformId;
  baseUrl: string;
  priority: number;
  label: string;
}

const DEFAULT_DOH_PROVIDERS = [
  "https://cloudflare-dns.com/dns-query",
  "https://dns.google/resolve",
  "https://dns.quad9.net:5053/dns-query",
];

/**
 * DNS-over-HTTPS resolver with in-memory TTL cache to bypass poisoned local UDP DNS.
 */
export class DoHResolver {
  private readonly cache = new Map<string, { ip: string; expiresAt: number }>();

  constructor(private readonly providers: string[] = DEFAULT_DOH_PROVIDERS) {}

  async resolveA(hostname: string, timeoutMs = 3000): Promise<string | null> {
    const now = Date.now();
    const hit = this.cache.get(hostname);
    if (hit && now < hit.expiresAt) return hit.ip;

    for (const provider of this.providers) {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), timeoutMs);
      try {
        const url = `${provider}?name=${encodeURIComponent(hostname)}&type=A`;
        const res = await fetch(url, {
          headers: { Accept: "application/dns-json" },
          signal: ctrl.signal,
        });
        if (!res.ok) continue;
        const data = (await res.json()) as { Answer?: { type: number; data: string; TTL?: number }[] };
        const aRecord = data.Answer?.find((a) => a.type === 1 && a.data);
        if (aRecord) {
          const ttlMs = Math.max(30, Math.min(600, aRecord.TTL ?? 120)) * 1000;
          this.cache.set(hostname, { ip: aRecord.data, expiresAt: now + ttlMs });
          return aRecord.data;
        }
      } catch {
        // try next DoH resolver
      } finally {
        clearTimeout(timer);
      }
    }
    return null;
  }
}

/**
 * Zero-VPS Multi-Transport Router rotating across direct, DoH, relay/proxy, and domestic fallback.
 */
export class TransportRouter {
  private readonly routes: TransportEndpoint[];
  private readonly breakers = new Map<string, CircuitBreaker>();

  constructor(routes: TransportEndpoint[], failureThreshold = 2, recoveryTimeoutMs = 15_000) {
    this.routes = [...routes].sort((a, b) => a.priority - b.priority);
    for (const r of this.routes) {
      this.breakers.set(r.id, new CircuitBreaker(failureThreshold, recoveryTimeoutMs));
    }
  }

  selectNext(nowMs = Date.now(), allowDomesticFallback = true): TransportEndpoint | null {
    for (const route of this.routes) {
      if (!allowDomesticFallback && route.mode === "domestic_fallback") continue;
      if (this.breakers.get(route.id)?.canExecute(nowMs)) return route;
    }
    return null;
  }

  reportSuccess(routeId: string): void {
    this.breakers.get(routeId)?.recordSuccess();
  }

  reportFailure(routeId: string, nowMs = Date.now()): void {
    this.breakers.get(routeId)?.recordFailure(nowMs);
  }

  getState(routeId: string): BreakerState {
    return this.breakers.get(routeId)?.state ?? "CLOSED";
  }
}

/**
 * Store-and-forward offline outbox keeping messages safe when every external route is unreachable.
 */
export class OfflineOutboxQueue {
  private readonly queue = new PriorityMessageQueue();

  buffer(msg: QueuedMessage): boolean {
    return this.queue.enqueue(msg);
  }

  flush(sender: (msg: QueuedMessage) => boolean): { delivered: number; deferred: number } {
    const retryLater: QueuedMessage[] = [];
    let delivered = 0;
    while (this.queue.size > 0) {
      const msg = this.queue.dequeue();
      if (!msg) break;
      if (sender(msg)) delivered++;
      else retryLater.push(msg);
    }
    for (const msg of retryLater) {
      this.queue.enqueue({ ...msg, idempotencyKey: undefined });
    }
    return { delivered, deferred: retryLater.length };
  }

  get pending(): number {
    return this.queue.size;
  }
}
