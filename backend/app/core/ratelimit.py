"""Small in-memory sliding-window rate limiter.

Adequate for a single instance. With several instances use a shared store (e.g. Redis) instead:
this is a documented limitation. Keys never contain passwords; email keys are hashed.
"""
import hashlib
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.config import get_settings


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: int) -> int | None:
        """Return None if allowed, else seconds until retry."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(window - (now - q[0])) + 1)
            q.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    # Uvicorn runs with --proxy-headers so request.client already reflects X-Forwarded-For
    # from trusted proxies only.
    return request.client.host if request.client else "unknown"


def hash_key(value: str) -> str:
    return hashlib.sha256(value.lower().encode()).hexdigest()[:24]


def enforce(request: Request, scope: str, limit: int, window: int, extra: str | None = None) -> None:
    if not get_settings().rate_limit_enabled:
        return
    key = f"{scope}:{client_ip(request)}" + (f":{hash_key(extra)}" if extra else "")
    retry = limiter.check(key, limit, window)
    if retry is not None:
        raise HTTPException(status_code=429, detail="Too many requests. Please try again later.",
                            headers={"Retry-After": str(retry)})
