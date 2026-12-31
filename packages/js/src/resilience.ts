import type { PlatformId } from "./types.js";

export type BreakerState = "CLOSED" | "OPEN" | "HALF_OPEN";

/**
 * Finite-state Circuit Breaker preventing cascading failures when an upstream platform degrades.
 */
export class CircuitBreaker {
  public state: BreakerState = "CLOSED";
  private failures = 0;
  private openedAtMs = 0;

  constructor(
    public readonly failureThreshold = 3,
    public readonly recoveryTimeoutMs = 15_000
  ) {}

  canExecute(nowMs = Date.now()): boolean {
    if (this.state === "CLOSED") return true;
    if (this.state === "OPEN" && nowMs - this.openedAtMs >= this.recoveryTimeoutMs) {
      this.state = "HALF_OPEN";
      return true;
    }
    return this.state === "HALF_OPEN";
  }

  recordSuccess(): void {
    this.failures = 0;
    this.state = "CLOSED";
  }

  recordFailure(nowMs = Date.now()): void {
    this.failures++;
    if (this.state === "HALF_OPEN" || this.failures >= this.failureThreshold) {
      this.state = "OPEN";
      this.openedAtMs = nowMs;
    }
  }
}

export function selectHealthyPlatform(
  order: PlatformId[],
  breakers: Partial<Record<PlatformId, CircuitBreaker>>,
  nowMs = Date.now()
): PlatformId | null {
  for (const pid of order) {
    const breaker = breakers[pid];
    if (!breaker || breaker.canExecute(nowMs)) return pid;
  }
  return null;
}

export async function sendWithFailover<T>(
  order: PlatformId[],
  breakers: Partial<Record<PlatformId, CircuitBreaker>>,
  executor: (platform: PlatformId) => Promise<T>
): Promise<{ platform: PlatformId; result: T }> {
  let lastError: unknown;
  for (const pid of order) {
    const breaker = breakers[pid] ?? (breakers[pid] = new CircuitBreaker());
    if (!breaker.canExecute()) continue;
    try {
      const result = await executor(pid);
      breaker.recordSuccess();
      return { platform: pid, result };
    } catch (err) {
      breaker.recordFailure();
      lastError = err;
    }
  }
  throw new Error(`ALL_PLATFORMS_UNAVAILABLE: ${String(lastError)}`);
}
