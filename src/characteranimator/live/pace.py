"""Keeps a live character at a steady number of pictures a second."""

from collections import deque

FPS = 30


class Pace:
    """Times are seconds on any clock that only goes forward."""

    def __init__(self, now: float):
        self._due = now
        self._last_second: deque[float] = deque()

    @property
    def pictures_per_second(self) -> int:
        """How many there were in the last second."""
        return len(self._last_second)

    def wait_after_picture(self, now: float) -> float:
        """Seconds until the next picture. After a hitch it goes on from now, without hurrying."""
        self._last_second.append(now)
        while self._last_second[0] <= now - 1:
            self._last_second.popleft()
        self._due = max(self._due + 1 / FPS, now)
        return self._due - now
