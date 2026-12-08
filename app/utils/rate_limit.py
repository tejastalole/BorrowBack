"""In-memory sliding-window rate limiter for sensitive endpoints."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from functools import wraps

from flask import current_app, jsonify, request
from flask_login import current_user


class RateLimiter:
    """Thread-safe sliding window rate limiter."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def is_allowed(self, key: str, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()


def rate_limit(max_requests: int = 10, window_seconds: int = 60, key_prefix: str = "api"):
    """Decorator limiting requests per client IP (and user ID if authenticated)."""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not current_app.config.get("RATE_LIMIT_ENABLED", True):
                return func(*args, **kwargs)

            ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown")
            ip = ip.split(",")[0].strip()
            user_part = (
                f"u:{current_user.id}"
                if getattr(current_user, "is_authenticated", False)
                else "anon"
            )
            key = f"{key_prefix}:{ip}:{user_part}"
            allowed, retry_after = rate_limiter.is_allowed(
                key, max_requests=max_requests, window_seconds=window_seconds
            )
            if not allowed:
                return (
                    jsonify(
                        {
                            "error": "Too many requests. Please try again shortly.",
                            "retry_after": retry_after,
                        }
                    ),
                    429,
                )
            return func(*args, **kwargs)

        return wrapper

    return decorator
