"""Quiets the background: what is far below the voice is turned down between the words."""

from collections import deque

import numpy as np

from characteranimator.sound.glide import ramp

SILENCE_DB = -120.0
USUAL_VOICE_DB, SOFTEST_VOICE_DB = -26.0, -42.0
FADES_PER_S = 2.0  # decibels by which the remembered loudness of the voice sinks
HOLD_S = 0.12
CLOSING_S = 0.08
STEEPNESS = 2.0


class Gate:
    """Hears each piece before it is played, so that it opens before a word begins."""

    def __init__(self, rate: int, piece: int, delay: int):
        self._seconds = piece / rate
        self._levels: deque[float] = deque(
            [SILENCE_DB], maxlen=round((HOLD_S * rate + delay) / piece)
        )
        self._voice_db = USUAL_VOICE_DB
        self._gain = 1.0
        self._firmness = 0.0

    def set(self, firmness: float) -> None:
        self._firmness = firmness

    def listen(self, piece: np.ndarray) -> None:
        level = 10 * np.log10(np.mean(piece * piece) + 1e-12)
        self._levels.append(level)
        sunk = self._voice_db - FADES_PER_S * self._seconds
        self._voice_db = max(level, sunk, SOFTEST_VOICE_DB)

    def apply(self, piece: np.ndarray) -> np.ndarray:
        wanted = self._wanted_gain()
        before = self._gain
        if wanted < before:
            wanted = max(wanted, before * np.exp(-self._seconds / CLOSING_S))
        self._gain = wanted
        if before == wanted == 1.0:
            return piece
        return piece * ramp(before, wanted, len(piece))

    def _wanted_gain(self) -> float:
        if not self._firmness:
            return 1.0
        threshold = self._voice_db - 38 + 18 * self._firmness
        below = max(0.0, threshold - max(self._levels))
        return 10 ** (-min(STEEPNESS * below, 60 * self._firmness) / 20)
