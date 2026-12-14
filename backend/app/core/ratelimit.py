"""Limitador de ritmo simple: Redis si está configurado, memoria en caso contrario."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from .config import get_settings

_lock = threading.Lock()
_mem: dict[str, deque] = defaultdict(deque)
_redis = None
_redis_tried = False


def get_redis():
    global _redis, _redis_tried
    url = get_settings().redis_url
    if not url:
        return None
    if _redis is None and not _redis_tried:
        _redis_tried = True
        try:
            import redis

            r = redis.Redis.from_url(url, socket_timeout=1.5, decode_responses=True)
            r.ping()
            _redis = r
        except Exception:
            _redis = None
    return _redis


def reset_for_tests() -> None:
    global _redis, _redis_tried
    _redis, _redis_tried = None, False
    _mem.clear()
    r = get_redis()
    if r is not None:
        for k in r.scan_iter("rl:*"):
            r.delete(k)


def hit(key: str, limit: int, window_s: int = 60) -> bool:
    """Registra un evento. Devuelve True si está dentro del límite."""
    r = get_redis()
    if r is not None:
        try:
            k = f"rl:{key}"
            n = r.incr(k)
            if n == 1:
                r.expire(k, window_s)
            return n <= limit
        except Exception:
            pass
    now = time.monotonic()
    with _lock:
        q = _mem[key]
        while q and now - q[0] > window_s:
            q.popleft()
        q.append(now)
        return len(q) <= limit
