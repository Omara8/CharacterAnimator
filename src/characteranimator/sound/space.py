"""The place a voice is heard in: an echo that comes back, and the sound of a room."""

import numpy as np

from characteranimator.sound.glide import Glide

ECHO_S = 0.27
ECHO_LOUDNESS, ECHO_RETURNS = 0.75, (0.2, 0.35)  # the second: always, and more with the amount

# Seconds between the walls. No two share a common beat, or the room would ring.
WALLS_S = (
    *(0.0113, 0.0137, 0.0171, 0.0199, 0.0229, 0.0263, 0.0307, 0.0349),
    *(0.0391, 0.0433, 0.0479, 0.0523, 0.0577, 0.0631, 0.0689, 0.0751),
)
ROOM_LOUDNESS = 1.3
RINGS_S = (0.25, 2.4)  # how long a room is heard: the smallest, and more with the amount
SOFT_WALLS = 0.12  # high sounds die away sooner


class Loop:
    """The last part of a sound, that can be heard again some samples later."""

    def __init__(self, lines: int, length: int):
        self._sound = np.zeros((lines, length))
        self._rows = np.arange(lines)[:, None]
        self._at = 0

    def back(self, delays: np.ndarray, count: int) -> np.ndarray:
        """`count` samples of each line, from its delay before now on."""
        places = self._at - delays[:, None] + np.arange(count)
        return self._sound[self._rows, places % self._sound.shape[1]]

    def add(self, piece: np.ndarray) -> None:
        count = piece.shape[1]
        self._sound[:, (self._at + np.arange(count)) % self._sound.shape[1]] = piece
        self._at = (self._at + count) % self._sound.shape[1]

    def clear(self) -> None:
        self._sound[:] = 0


class Echo:
    def __init__(self, rate: int, amount: float):
        self._delay = np.array([round(rate * ECHO_S)])
        self._loop = Loop(1, 2 * self._delay[0])
        self._target = amount
        self._amount = Glide(amount)

    def set(self, amount: float) -> None:
        self._target = amount

    def apply(self, piece: np.ndarray) -> np.ndarray:
        amount = self._amount.toward(self._target, len(piece))
        returned = self._loop.back(self._delay, len(piece))[0]
        always, more = ECHO_RETURNS
        self._loop.add((piece + (always + more * amount) * returned)[None])
        if not self._target and not self._amount.value:
            return piece
        return piece + ECHO_LOUDNESS * amount * returned


class Room:
    """Sound that goes back and forth between many walls, each time softer and duller."""

    def __init__(self, rate: int, amount: float):
        self._delays = np.round(np.array(WALLS_S) * rate).astype(np.int64)
        lines = len(WALLS_S)
        self._loop = Loop(lines, self._delays.max() + round(rate * 0.02))
        self._mix = _spread_evenly(lines)
        self._signs = np.where(np.arange(lines) % 3 == 0, -1.0, 1.0)[:, None] / np.sqrt(lines)
        self._target = amount
        self._amount = Glide(amount)
        self._is_empty = True

    def set(self, amount: float) -> None:
        self._target = amount

    def apply(self, piece: np.ndarray) -> np.ndarray:
        amount = self._amount.toward(self._target, len(piece))
        if not self._target and not self._amount.value:
            self._empty()
            return piece
        self._is_empty = False
        returned = self._loop.back(self._delays + 1, len(piece) + 2)
        dull = SOFT_WALLS * (returned[:, :-2] + returned[:, 2:])
        dull += (1 - 2 * SOFT_WALLS) * returned[:, 1:-1]
        smallest, more = RINGS_S
        rings_s = smallest + more * self._amount.value
        softer = 10 ** (-3 * np.array(WALLS_S) / rings_s)
        self._loop.add(self._signs * piece + self._mix @ (dull * softer[:, None]))
        return piece + ROOM_LOUDNESS * amount * (self._signs[:, 0] @ dull)

    def _empty(self) -> None:
        if not self._is_empty:
            self._loop.clear()
            self._is_empty = True


def _spread_evenly(lines: int) -> np.ndarray:
    """Sends each line to all others without making the whole louder (a Hadamard matrix)."""
    mix = np.ones((1, 1))
    while len(mix) < lines:
        mix = np.block([[mix, mix], [mix, -mix]])
    return mix / np.sqrt(lines)
