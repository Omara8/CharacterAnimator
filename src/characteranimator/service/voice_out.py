"""Hands the voice to other programs on this PC, without playing it on this PC's speakers.

A browser source in Streamlabs or OBS opens `voice.html`, which fetches the sound from the service.
"""

from collections.abc import Iterator
from contextlib import suppress
from queue import Empty, Queue
from threading import Lock

import numpy as np

RATE = 48000  # samples per second
SAMPLE = np.dtype("<f4")
MOST_WAITING = 50  # pieces for a listener that is slow; then the oldest are dropped
ALIVE_S = 0.5  # without a voice, a listener that has left is noticed this often
STILL_HERE = np.zeros(1, SAMPLE).tobytes()
# How much later than a picture the voice reaches a stream: what the page keeps ready and the
# browser source collects, less the way of the picture.
BEHIND_PICTURE_S = 0.04


class VoiceOut:
    """`send` belongs to one thread; every listener has one of its own."""

    def __init__(self):
        self._lock = Lock()
        self._listeners: set[Queue[bytes]] = set()

    @property
    def is_heard(self) -> bool:
        """Whether another program receives the voice now."""
        return bool(self._listeners)

    def send(self, samples: np.ndarray) -> None:
        """One channel from -1 to 1, at `RATE`. Never waits."""
        piece = np.clip(samples, -1, 1).astype(SAMPLE).tobytes()
        with self._lock:
            for waiting in self._listeners:
                if waiting.full():
                    with suppress(Empty):  # its listener was a moment quicker
                        waiting.get_nowait()
                waiting.put_nowait(piece)

    def listen(self) -> Iterator[bytes]:
        """The voice from the first call of `next` on, as bytes of `SAMPLE`. Has no end; close it
        to stop listening."""
        waiting: Queue[bytes] = Queue(MOST_WAITING)
        with self._lock:
            self._listeners.add(waiting)
        try:
            while True:
                try:
                    piece = waiting.get(timeout=ALIVE_S)
                except Empty:
                    piece = STILL_HERE
                yield piece
        finally:
            with self._lock:
                self._listeners.discard(waiting)
