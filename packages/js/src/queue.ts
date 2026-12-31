export type MessagePriority = "critical" | "high" | "normal" | "low";

const PRIORITY_RANK: Record<MessagePriority, number> = {
  critical: 0,
  high: 1,
  normal: 2,
  low: 3,
};

export interface QueuedMessage {
  id: string;
  chatId: string;
  text: string;
  priority: MessagePriority;
  idempotencyKey?: string;
}

/**
 * Strict O(1) enqueue & O(1) dequeue 4-lane bucketed Priority Queue with idempotency dedup.
 * Eliminates O(n) scans, splice(), and shift() array memmoves entirely.
 */
export class PriorityMessageQueue {
  private readonly buckets: QueuedMessage[][] = [[], [], [], []];
  private readonly heads = [0, 0, 0, 0];
  private readonly seenKeys = new Set<string>();
  private _size = 0;

  enqueue(msg: QueuedMessage): boolean {
    if (msg.idempotencyKey) {
      if (this.seenKeys.has(msg.idempotencyKey)) return false;
      this.seenKeys.add(msg.idempotencyKey);
    }
    const lane = PRIORITY_RANK[msg.priority];
    this.buckets[lane].push(msg);
    this._size++;
    return true;
  }

  dequeue(): QueuedMessage | undefined {
    if (this._size === 0) return undefined;
    for (let lane = 0; lane < 4; lane++) {
      const head = this.heads[lane];
      const bucket = this.buckets[lane];
      if (head < bucket.length) {
        const item = bucket[head];
        this.heads[lane] = head + 1;
        this._size--;
        if (this.heads[lane] === bucket.length) {
          bucket.length = 0;
          this.heads[lane] = 0;
        } else if (head >= 1024 && head * 2 >= bucket.length) {
          this.buckets[lane] = bucket.slice(head);
          this.heads[lane] = 0;
        }
        return item;
      }
    }
    return undefined;
  }

  get size(): number {
    return this._size;
  }
}
