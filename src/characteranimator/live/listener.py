"""Turns sound that arrives in uneven lumps into one thing heard for every picture."""

from dataclasses import replace

import numpy as np

from characteranimator.live.hearing import SILENCE, Ear, Heard

PATIENCE = 3  # pictures without any sound before it counts as silence
Piece = tuple[int, np.ndarray]  # samples per second, and one channel from -1 to 1


class Listener:
    def __init__(self, fps: int):
        self._fps, self._rate = fps, 0
        self._ear: Ear | None = None
        self._waiting: list[Piece] = []
        self._last = SILENCE
        self._pictures_without = 0

    def take(self, rate: int, samples: np.ndarray) -> None:
        self._waiting.append((rate, samples))

    def heard(self) -> Heard:
        """What came in since the last call."""
        pieces, self._waiting = self._waiting, []
        if not pieces:
            # Sound comes in lumps, so a single empty picture does not mean silence.
            self._pictures_without += 1
            if self._pictures_without > PATIENCE:
                self._last = SILENCE
            return replace(self._last, is_stressed=False)
        self._pictures_without = 0
        rate = pieces[-1][0]
        if self._ear is None or rate != self._rate:
            self._rate, self._ear = rate, Ear(rate, self._fps)
        samples = [piece for its_rate, piece in pieces if its_rate == rate]
        self._last = self._ear.listen(np.concatenate(samples))
        return self._last
