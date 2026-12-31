"""Takes away the rumble of tables, wind and breath below a voice. It cannot be heard, but it would
use up the loudness that the voice needs."""

import numpy as np

CUT_BELOW_HZ = 45
SHARPNESSES = (0.5412, 1.3066)  # of the two steps; together they leave the voice as it is


class RumbleCut:
    """For pieces of always the same length."""

    def __init__(self, rate: int, piece: int):
        self._steps = [_Step(rate, piece, sharpness) for sharpness in SHARPNESSES]

    def apply(self, piece: np.ndarray) -> np.ndarray:
        for step in self._steps:
            piece = step.apply(piece)
        return piece


class _Step:
    """A filter that remembers two numbers. A whole piece is worked out at once: what the piece
    itself brings, and what the two numbers still add to it."""

    def __init__(self, rate: int, piece: int, sharpness: float):
        angle = 2 * np.pi * CUT_BELOW_HZ / rate
        turn, width = np.cos(angle), np.sin(angle) / (2 * sharpness)
        most = 1 + width
        first, second = (1 + turn) / 2 / most, -(1 + turn) / most
        back = (-2 * turn / most, (1 - width) / most)
        step = np.array([[-back[0], 1.0], [-back[1], 0.0]])
        takes = np.array([second - back[0] * first, first - back[1] * first])
        powers = [np.eye(2)]
        for _ in range(piece):
            powers.append(step @ powers[-1])
        self._left_over = np.array([power[0] for power in powers[:-1]])
        self._answer = np.concatenate([[first], self._left_over[:-1] @ takes])
        self._keeps = powers[-1]
        self._learns = np.array([power @ takes for power in reversed(powers[:-1])])
        self._memory = np.zeros(2)

    def apply(self, piece: np.ndarray) -> np.ndarray:
        made = np.convolve(piece, self._answer)[: len(piece)] + self._left_over @ self._memory
        self._memory = self._keeps @ self._memory + piece @ self._learns
        return made
