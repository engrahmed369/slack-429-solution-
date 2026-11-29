"""
Idempotent Slack event queue worker.

Provides per-channel FIFO ordering, deduplication, HTTP 429 exponential
backoff with Retry-After support, and staggered outage catch-up.
"""
from collections import defaultdict, deque
from dataclasses import dataclass
import logging
import random
import time
from typing import Callable

logger = logging.getLogger("slack_429_solution.worker")


class RateLimitError(Exception):
    def __init__(self, retry_after: float | None = None):
        super().__init__("HTTP 429 Too Many Requests")
        self.retry_after = retry_after


@dataclass(frozen=True)
class JobEvent:
    channel_id: str
    event_ts: str
    event_type: str
    payload: dict

    @property
    def idempotency_key(self) -> str:
        return f"evt:{self.channel_id}:{self.event_ts}:{self.event_type}"


class IdempotencyStore:
    """In-memory deduplication store (swap with Redis SET NX EX in production)."""

    def __init__(self) -> None:
        self._seen: set[str] = set()

    def claim(self, key: str) -> bool:
        if key in self._seen:
            return False
        self._seen.add(key)
        return True


class ChannelQueueWorker:
    def __init__(
        self,
        dedupe: IdempotencyStore,
        handler: Callable[[JobEvent], None],
        sleep_fn: Callable[[float], None] = time.sleep,
        max_retries: int = 4,
    ) -> None:
        self.dedupe = dedupe
        self.handler = handler
        self.sleep_fn = sleep_fn
        self.max_retries = max_retries
        self.queues: dict[str, deque[JobEvent]] = defaultdict(deque)

    def enqueue(self, event: JobEvent) -> bool:
        if not self.dedupe.claim(event.idempotency_key):
            logger.info("Duplicate event skipped: %s", event.idempotency_key)
            return False
        self.queues[event.channel_id].append(event)
        return True

    def process_channel(self, channel_id: str) -> int:
        processed = 0
        q = self.queues[channel_id]
        while q:
            event = q.popleft()
            self._execute_with_backoff(event)
            processed += 1
        return processed

    def _execute_with_backoff(self, event: JobEvent) -> None:
        for attempt in range(self.max_retries + 1):
            try:
                self.handler(event)
                return
            except RateLimitError as err:
                if attempt == self.max_retries:
                    logger.error("Max retries reached for %s", event.idempotency_key)
                    raise
                delay = err.retry_after if err.retry_after is not None else min(30.0, float(2 ** attempt))
                logger.warning("429 on %s; backing off %.2fs", event.idempotency_key, delay)
                self.sleep_fn(delay)


def staggered_catchup(
    channels: list[str],
    fetch_missed: Callable[[str], list[JobEvent]],
    worker: ChannelQueueWorker,
    sleep_fn: Callable[[float], None] = time.sleep,
    min_delay: float = 0.5,
    max_delay: float = 1.5,
) -> int:
    """Replay missed events one channel at a time with jitter to prevent wake-up bursts."""
    enqueued = 0
    for idx, ch in enumerate(channels):
        for evt in fetch_missed(ch):
            if worker.enqueue(evt):
                enqueued += 1
        if idx < len(channels) - 1:
            sleep_fn(random.uniform(min_delay, max_delay))
    return enqueued
