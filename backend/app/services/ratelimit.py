import threading
import time
from collections.abc import Callable


class TokenBucket:
    """Blocks callers so that at most ``per_minute`` acquisitions happen per minute (bursts up to 1)."""

    def __init__(
        self,
        per_minute: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.interval = 60.0 / max(per_minute, 1)
        self._clock = clock
        self._sleep = sleep
        self._next = clock()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            now = self._clock()
            wait = self._next - now
            self._next = max(now, self._next) + self.interval
        if wait > 0:
            self._sleep(wait)


_shared: dict[tuple[str, int], TokenBucket] = {}
_shared_lock = threading.Lock()


def shared_bucket(name: str, per_minute: int) -> TokenBucket:
    """Process-wide limiter, e.g. one for agent calls made by preview requests."""
    with _shared_lock:
        key = (name, per_minute)
        if key not in _shared:
            _shared[key] = TokenBucket(per_minute)
        return _shared[key]
