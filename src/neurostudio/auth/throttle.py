"""Bound password work for one launcher without storing credentials or identifiers."""

from collections import Counter, deque
import math
from threading import Lock
from time import monotonic


class AuthThrottle:
    WINDOW = 60
    GLOBAL_LIMIT = 120
    LIMITS = {
        "register": 5,
        "login": 10,
        "password": 5,
        "resend-verification": 3,
        "forgot-password": 5,
        "change-email": 4,
        "verify-email": 6,
        "reset-password": 6,
        "confirm-email": 6,
        "sign-out-all": 5,
        "close-account": 4,
    }

    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.events = deque()
        self.counts = Counter()

    def retry_after(self, action: str, peer: str) -> int:
        """Reserve a slot or return seconds until both windows allow a retry."""
        key = (action, peer)
        with self.lock:
            now = self.clock()
            while self.events and self.events[0][0] <= now - self.WINDOW:
                _, expired = self.events.popleft()
                self.counts[expired] -= 1
                if not self.counts[expired]:
                    del self.counts[expired]
            if self.counts[key] >= self.LIMITS[action]:
                oldest = next(t for t, k in self.events if k == key)
            elif len(self.events) >= self.GLOBAL_LIMIT:
                oldest = self.events[0][0]
            else:
                self.events.append((now, key))
                self.counts[key] += 1
                return 0
            return max(1, math.ceil(oldest + self.WINDOW - now))
