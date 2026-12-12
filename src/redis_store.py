"""Redis-backed idempotency store using atomic SET NX EX."""
from typing import Protocol


class RedisLike(Protocol):
    def set(self, name: str, value: str, nx: bool = False, ex: int | None = None) -> bool | None: ...


class RedisIdempotencyStore:
    """Claims event keys atomically in Redis with a TTL to prevent duplicate execution."""

    def __init__(self, client: RedisLike, ttl_seconds: int = 86400) -> None:
        self._client = client
        self._ttl_seconds = ttl_seconds

    def claim(self, key: str) -> bool:
        result = self._client.set(key, "1", nx=True, ex=self._ttl_seconds)
        return bool(result)
