export class TokenBucketRateLimiter {
  private tokens: number;
  private lastRefill: number;

  constructor(
    public readonly rps: number = 20,
    public readonly burst: number = 30,
    nowMs: number = Date.now()
  ) {
    this.tokens = burst;
    this.lastRefill = nowMs;
  }

  tryAcquire(cost = 1, nowMs = Date.now()): { allowed: boolean; waitMs: number } {
    const elapsedSec = Math.max(0, (nowMs - this.lastRefill) / 1000);
    this.tokens = Math.min(this.burst, this.tokens + elapsedSec * this.rps);
    this.lastRefill = nowMs;
    if (this.tokens >= cost) {
      this.tokens -= cost;
      return { allowed: true, waitMs: 0 };
    }
    return { allowed: false, waitMs: Math.ceil(((cost - this.tokens) / this.rps) * 1000) };
  }

  async acquire(cost = 1): Promise<void> {
    while (true) {
      const { allowed, waitMs } = this.tryAcquire(cost);
      if (allowed) return;
      await new Promise((resolve) => setTimeout(resolve, Math.max(5, waitMs)));
    }
  }
}
