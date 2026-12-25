"""Understands what is said while it is said. The reading is done in a thread of its own."""

import logging
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Protocol

import numpy as np

from characteranimator.live.attention import Attention
from characteranimator.live.hearing import CLOSED_BELOW
from characteranimator.live.reading import Reader
from characteranimator.performance.meaning import Moment

logger = logging.getLogger(__name__)


class WordEar(Protocol):
    """Turns sound into text. Only ever used in one thread."""

    def wake(self) -> None:
        """Raises an error in plain words, with its `fix`, when this PC cannot do it."""

    def hear(self, rate: int, samples: np.ndarray) -> str: ...

    def sleep(self) -> None:
        """Gives back the graphics memory."""


class LiveWords:
    def __init__(self, ear: WordEar, fps: int):
        self._ear, self._fps = ear, fps
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="words")
        self._is_wanted = False
        self._waking: Future[None] | None = None
        self.problem = ""
        self._start_over()

    def want(self, is_wanted: bool) -> None:
        """Whether there is anything to listen to. May be called as often as one likes."""
        if is_wanted == self._is_wanted:
            return
        self._is_wanted, self.problem = is_wanted, ""
        self._start_over()
        if is_wanted:
            self._waking = self._thread.submit(self._ear.wake)
        else:
            self._waking = None
            self._thread.submit(self._ear.sleep)

    def take(self, rate: int, samples: np.ndarray) -> None:
        if self._is_awake:
            self._attention.take(rate, samples)

    def noticed(self, level: float) -> tuple[Moment, ...]:
        """What is new since the last picture. `level` is how loud the voice is now, 0 to 1."""
        if self._waking and self._waking.done():
            waking, self._waking = self._waking, None
            self._is_awake = self._went_well(waking)
        self._pictures += 1
        self._attention.notice(level >= CLOSED_BELOW)
        new = self._finished_reading()
        if self._is_awake and self._reading is None:
            self._read_on()
        return new

    def _finished_reading(self) -> tuple[Moment, ...]:
        if self._reading is None or not self._reading.done():
            return ()
        reading, self._reading = self._reading, None
        if not self._went_well(reading):
            self._start_over()
            return ()
        now = self._pictures / self._fps
        return self._reader.read(reading.result(), now, is_whole=self._is_whole)

    def _read_on(self) -> None:
        if stretch := self._attention.next_stretch():
            self._is_whole = stretch.is_whole
            self._reading = self._thread.submit(self._ear.hear, stretch.rate, stretch.samples)

    def _went_well(self, job: Future) -> bool:
        """After a failure it stays without words until it is wanted anew."""
        error = job.exception()
        if error is None:
            return True
        logger.error("The words of the live voice are not understood", exc_info=error)
        what, fix = str(error).rstrip("."), getattr(error, "fix", "")
        self.problem = f"The moves do not follow your words: {what}." + (f" {fix}." if fix else "")
        return False

    def close(self) -> None:
        self._thread.shutdown(wait=False, cancel_futures=True)

    def _start_over(self) -> None:
        self._attention, self._reader = Attention(self._fps), Reader()
        self._reading: Future[str] | None = None
        self._is_awake = self._is_whole = False
        self._pictures = 0
