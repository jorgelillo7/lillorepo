"""Tiny in-process rate limiter for abuse basics on public endpoints.

Per-instance state only — Cloud Run instances don't share it. That is the
point: this blunts bursts and dumb bots at zero cost, it is not a
bookkeeping-grade quota system.
"""

import time
from collections import deque

from flask import request

# Keys held before the ones whose window has passed are dropped.
PRUNE_ABOVE = 10_000


class RateLimiter:
    """Sliding-window counter: at most `max_events` per `window_seconds`
    per key (typically the client IP)."""

    def __init__(self, max_events: int, window_seconds: float):
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._events: dict[str, deque] = {}
        self._prune_at = PRUNE_ABOVE

    def allow(self, key: str) -> bool:
        """Record an attempt for `key`; False when the window is full."""
        now = time.monotonic()
        window = self._events.setdefault(key, deque())
        while window and now - window[0] > self.window_seconds:
            window.popleft()
        if len(window) >= self.max_events:
            return False
        window.append(now)
        if len(self._events) > self._prune_at:
            self._events = {
                k: q
                for k, q in self._events.items()
                if q and now - q[-1] <= self.window_seconds
            }
            # Doubling from what is left keeps a busy window from rebuilding
            # the whole dict on every call.
            self._prune_at = max(PRUNE_ABOVE, 2 * len(self._events))
        return True

    def reset(self) -> None:
        self._events.clear()


def client_ip() -> str:
    """The caller's address, for keying a limiter.

    Cloud Run appends the connecting address as the last X-Forwarded-For
    entry; anything before it is whatever the client sent, so keying on the
    first entry let a fresh spoofed value per request skip every limit. This
    assumes Cloud Run is the only proxy in front (no load balancer, which
    would append its own address after the client's).
    """
    forwarded = request.headers.get("X-Forwarded-For", "")
    hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
    return hops[-1] if hops else (request.remote_addr or "?")
