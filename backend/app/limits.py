"""Slows down guessing and flooding. Counts live in memory, which is enough for a single API process."""

import time
from collections import deque

from fastapi import Request


class Limiter:
    def __init__(self) -> None:
        self._seen: dict[tuple[str, str], tuple[float, deque[float]]] = {}

    def allow(self, what: str, who: str, most: int, seconds: float) -> bool:
        """Counts this try and says whether it is still within the limit."""
        now = time.monotonic()
        if len(self._seen) > 10_000:  # forget everyone whose time is up
            self._seen = {k: (s, q) for k, (s, q) in self._seen.items() if q and q[-1] > now - s}
        recent = self._seen.setdefault((what, who), (seconds, deque()))[1]
        while recent and recent[0] < now - seconds:
            recent.popleft()
        if len(recent) >= most:
            return False
        recent.append(now)
        return True

    def forget(self, what: str, who: str) -> None:
        self._seen.pop((what, who), None)


def address(request: Request) -> str:
    return request.client.host if request.client else ""


def limiter(request: Request) -> Limiter:
    found: Limiter = request.app.state.limiter
    return found
