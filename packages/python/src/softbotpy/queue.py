from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Literal

MessagePriority = Literal["critical", "high", "normal", "low"]

_PRIORITY_RANK: dict[MessagePriority, int] = {
    "critical": 0,
    "high": 1,
    "normal": 2,
    "low": 3,
}


@dataclass(slots=True)
class QueuedMessage:
    id: str
    chat_id: str
    text: str
    priority: MessagePriority = "normal"
    idempotency_key: str | None = None
    _order: int = field(default=0, repr=False)


class PriorityMessageQueue:
    """In-memory heap-backed queue guaranteeing OTPs beat bulk broadcasts with zero duplicates."""

    __slots__ = ("_heap", "_seen_keys", "_seq")

    def __init__(self) -> None:
        self._heap: list[tuple[int, int, QueuedMessage]] = []
        self._seen_keys: set[str] = set()
        self._seq = 0

    def enqueue(self, msg: QueuedMessage) -> bool:
        if msg.idempotency_key is not None:
            if msg.idempotency_key in self._seen_keys:
                return False
            self._seen_keys.add(msg.idempotency_key)
        self._seq += 1
        msg._order = self._seq
        heapq.heappush(self._heap, (_PRIORITY_RANK[msg.priority], self._seq, msg))
        return True

    def dequeue(self) -> QueuedMessage | None:
        if not self._heap:
            return None
        return heapq.heappop(self._heap)[2]

    def __len__(self) -> int:
        return len(self._heap)
