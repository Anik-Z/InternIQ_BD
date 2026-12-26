"""Redis-backed sliding-window rate limiter with in-memory fallback."""
import time
import os
import logging

log = logging.getLogger("interniq.rate_limit")

try:
    import redis as redis_lib  # type: ignore
    _REDIS_AVAILABLE = True
except Exception:
    redis_lib = None  # type: ignore
    _REDIS_AVAILABLE = False

_rate_windows: dict[str, list[float]] = {}
_redis_client = None


def _get_redis():
    global _redis_client
    if not _REDIS_AVAILABLE:
        return None
    if _redis_client is not None and _redis_client is not False:
        return _redis_client
    if _redis_client is False:
        return None  # previously failed; stay on the in-memory fallback
    url = os.getenv("REDIS_URL")
    if not url:
        return None
    try:
        _redis_client = redis_lib.from_url(url, decode_responses=True)
        _redis_client.ping()
        return _redis_client
    except Exception as exc:
        log.warning("Redis unavailable, falling back to in-memory rate limiter: %s", exc)
        _redis_client = False  # sentinel: tried and failed
        return None


class RateLimiter:
    """Sliding-window rate limiter. Redis-backed when available, in-memory otherwise."""

    def __init__(self, limit: int, window_seconds: int = 60):
        self.limit = limit
        self.window_seconds = window_seconds

    def is_allowed(self, key: str) -> tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        r = _get_redis()
        now = time.time()
        if r is not None:
            try:
                pipe = r.pipeline()
                pipe.zadd(f"ratelimit:{key}", {str(now): now})
                pipe.expire(f"ratelimit:{key}", self.window_seconds + 5)
                pipe.zremrangebyscore(f"ratelimit:{key}", 0, now - self.window_seconds)
                pipe.zcard(f"ratelimit:{key}")
                results = pipe.execute()
                count = results[3]
                if count <= self.limit:
                    return True, 0
                # Estimate retry after from oldest entry in window
                oldest = r.zrange(f"ratelimit:{key}", 0, 0, withscores=True)
                if oldest:
                    retry_after = int(oldest[0][1] + self.window_seconds - now) + 1
                else:
                    retry_after = self.window_seconds
                return False, max(1, retry_after)
            except Exception as exc:
                log.warning("Redis rate limit error, falling back: %s", exc)
                return self._local_is_allowed(key, now)
        return self._local_is_allowed(key, now)

    def _local_is_allowed(self, key: str, now: float) -> tuple[bool, int]:
        window = [stamp for stamp in _rate_windows.get(key, []) if now - stamp < self.window_seconds]
        if len(window) >= self.limit:
            retry_after = int(window[0] + self.window_seconds - now) + 1 if window else self.window_seconds
            return False, max(1, retry_after)
        window.append(now)
        _rate_windows[key] = window
        if len(_rate_windows) > 5000:
            for old_key, stamps in list(_rate_windows.items()):
                if not stamps or now - stamps[-1] >= self.window_seconds:
                    _rate_windows.pop(old_key, None)
        return True, 0


# Pre-configured limiters (limits overridable per deployment; defaults per spec)
AUTH_LIMITER = RateLimiter(limit=int(os.getenv("RATE_LIMIT_AUTH_PER_MINUTE", "30")), window_seconds=60)
API_LIMITER = RateLimiter(limit=int(os.getenv("RATE_LIMIT_API_PER_MINUTE", "180")), window_seconds=60)
