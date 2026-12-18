import math
import time
from collections.abc import Callable
from threading import Lock


class InMemoryRateLimiter:
    """Thread-safe fixed-window rate limiter with periodic stale-key cleanup."""

    def __init__(
        self,
        *,
        max_requests: int,
        window_seconds: int,
        clock: Callable[[], float] = time.monotonic,
        max_entries: int = 10_000,
    ) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be at least 1")
        if window_seconds < 1:
            raise ValueError("window_seconds must be at least 1")
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")

        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._lock = Lock()
        self._entries: dict[str, tuple[float, int]] = {}

    @property
    def tracked_entries(self) -> int:
        with self._lock:
            return len(self._entries)

    def _prune(self, now: float) -> None:
        stale_keys = [
            key
            for key, (window_start, _) in self._entries.items()
            if now - window_start >= self.window_seconds
        ]
        for key in stale_keys:
            self._entries.pop(key, None)

        if len(self._entries) >= self.max_entries:
            overflow = len(self._entries) - self.max_entries + 1
            oldest = sorted(
                self._entries.items(),
                key=lambda item: item[1][0],
            )[:overflow]
            for key, _ in oldest:
                self._entries.pop(key, None)

    def allow(self, key: str) -> int | None:
        """Record an attempt and return retry-after seconds when limited."""
        now = self._clock()
        with self._lock:
            self._prune(now)
            entry = self._entries.get(key)
            if entry is None or now - entry[0] >= self.window_seconds:
                self._entries[key] = (now, 1)
                return None

            window_start, count = entry
            if count >= self.max_requests:
                retry_after = max(
                    1,
                    math.ceil(self.window_seconds - (now - window_start)),
                )
                return retry_after

            self._entries[key] = (window_start, count + 1)
            return None
