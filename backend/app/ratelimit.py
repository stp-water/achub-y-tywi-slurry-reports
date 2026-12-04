"""Very small in-memory rate limiter (no IP addresses are stored on disk).

Counts are lost on restart, which is acceptable for spam protection.
"""
import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_events: int, per_seconds: int):
        self.max_events, self.per_seconds = max_events, per_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> int | None:
        """Record one attempt. Returns None if allowed, or seconds to wait."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.per_seconds:
                q.popleft()
            if len(q) >= self.max_events:
                return int(self.per_seconds - (now - q[0])) + 1
            q.append(now)
            return None

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)
