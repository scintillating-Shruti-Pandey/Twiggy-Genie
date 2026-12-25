"""Small single-process rate limiter for sensitive account endpoints."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

_lock = threading.Lock()
_events: dict[str, deque[float]] = defaultdict(deque)


def allow_attempt(key: str, limit: int, window_seconds: int) -> bool:
    now = time.monotonic()
    with _lock:
        events = _events[key]
        while events and now - events[0] >= window_seconds:
            events.popleft()
        if len(events) >= limit:
            return False
        events.append(now)
        if len(_events) > 5000:
            for expired_key in [name for name, values in _events.items() if not values or now - values[-1] >= window_seconds]:
                _events.pop(expired_key, None)
    return True
