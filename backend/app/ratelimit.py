"""Tiny in-memory sliding-window rate limiter.

Tradeoff: counters live in each worker process, so with N gunicorn workers the
effective limit is up to N x the configured value, and counters reset on restart.
That is fine for spam control on a company website. If you need exact limits,
swap this for Redis (same interface) or add nginx `limit_req` (see deploy/nginx.conf,
which already does this as the first line of defence).
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from .security import client_ip

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def limit(bucket: str, max_hits: int, window_s: int):
    def dep(request: Request) -> None:
        key = f"{bucket}:{client_ip(request)}"
        now = time.monotonic()
        with _lock:
            q = _hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= max_hits:
                retry = int(window_s - (now - q[0])) + 1
                raise HTTPException(429, "Too many requests, please try again later",
                                    headers={"Retry-After": str(retry)})
            q.append(now)
            if len(_hits) > 50_000:  # crude memory guard
                _hits.clear()
    return dep
