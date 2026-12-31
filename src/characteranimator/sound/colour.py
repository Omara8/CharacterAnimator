"""What a robot's throat and a small loudspeaker do to a voice, and the guard against overload."""

import numpy as np

from characteranimator.sound.glide import Glide

BUZZ_HZ, BUZZ = 62, 0.45
CRACKLE = 7.0  # how far the small loudspeaker of a radio is driven beyond what it can do
SOFT_FROM, LOUDEST = 0.8, 0.98


class Buzz:
    """Makes a voice tremble quickly and evenly, like a machine."""

    def __init__(self, rate: int, robot: float):
        self._turn = 2 * np.pi * BUZZ_HZ / rate
        self._angle = 0.0
        self._target = robot
        self._amount = Glide(robot)

    def set(self, robot: float) -> None:
        self._target = robot

    def apply(self, piece: np.ndarray) -> np.ndarray:
        depth = BUZZ * self._amount.toward(self._target, len(piece))
        angles = self._angle + self._turn * np.arange(1, len(piece) + 1)
        self._angle = angles[-1] % (2 * np.pi)
        if not self._target and not self._amount.value:
            return piece
        return (
            piece * (1 - depth + depth * np.sin(angles)) / np.sqrt(1 - 2 * depth + 1.5 * depth**2)
        )


class Loudspeaker:
    def __init__(self, radio: float):
        self._target = radio
        self._amount = Glide(radio)

    def set(self, radio: float) -> None:
        self._target = radio

    def apply(self, piece: np.ndarray) -> np.ndarray:
        amount = self._amount.toward(self._target, len(piece))
        if not self._target and not self._amount.value:
            return piece
        drive = CRACKLE * np.maximum(amount, 1e-3)
        return np.tanh(drive * piece) / drive * (1 + 0.4 * amount)


def hold_back(piece: np.ndarray) -> np.ndarray:
    """Rounds off what is too loud. Everything else stays as it is."""
    if np.abs(piece).max() <= SOFT_FROM:
        return piece
    room = LOUDEST - SOFT_FROM
    over = np.maximum(np.abs(piece) - SOFT_FROM, 0)
    return np.sign(piece) * (np.minimum(np.abs(piece), SOFT_FROM) + room * np.tanh(over / room))
