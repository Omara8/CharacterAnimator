"""Plays moves the moment they are asked for. A new move takes over from one still going on."""

from dataclasses import dataclass

import numpy as np

from characteranimator.performance.choreography import (
    SHAKE_HZ,
    SWELL_IN_S,
    SWELL_OUT_S,
    WAG_HZ,
    sized,
    swell,
)
from characteranimator.performance.footsteps import LEFT, RIGHT
from characteranimator.performance.hands import HANDS
from characteranimator.performance.move import BODY_CHANNELS, Lean, Move
from characteranimator.performance.moves import move_named

LINGER_S = 0.75  # the last pose of a move stays this long before the hands go down
REST = "rest"


@dataclass(frozen=True)
class _Key:
    time: float
    pose: np.ndarray
    is_gesture: bool


@dataclass(frozen=True)
class _Swell:
    lean: Lean
    start: float
    size: float

    @property
    def is_over_at(self) -> float:
        return self.start + SWELL_IN_S + self.lean.hold + SWELL_OUT_S


class MovePlayer:
    """Times are seconds on the show's own clock."""

    def __init__(self):
        rest = _Key(0.0, HANDS[REST].numbers(), False)
        self._keys: dict[int, list[_Key]] = {LEFT: [rest], RIGHT: [rest]}
        self._swells: list[_Swell] = []
        self._wags: dict[int, tuple[float, float]] = {LEFT: (0.0, 0.0), RIGHT: (0.0, 0.0)}
        self._ends = 0.0

    def is_busy(self, now: float) -> bool:
        return now < self._ends

    def rest_until(self, now: float, end: float) -> None:
        """Lets go of the move going on, and counts as busy until `end`."""
        for side in (LEFT, RIGHT):
            self._keys[side] = [*self._passed(side, now), _Key(now, HANDS[REST].numbers(), False)]
        self._ends = end

    def start(self, name: str, now: float, size: float = 1.0, *, mirrored: bool = False) -> None:
        """Raises ValueError for a move that does not exist."""
        move = move_named(name)
        if move is None:
            raise ValueError(f"unknown move: {name}")
        if mirrored:
            move = move.mirrored()
        # Written times count from a word; here the first thing the move does happens at once.
        word = now - min([key.at for key in move.hands] + [lean.at for lean in move.body])
        hands_end = word + max(key.at for key in move.hands) + LINGER_S
        for side in (LEFT, RIGHT):
            self._plan_hand(side, move, word, now, hands_end, size)
        swells = [_Swell(lean, word + lean.at, size) for lean in move.body]
        self._swells += swells
        self._ends = max([hands_end, *(one.is_over_at for one in swells)])

    def _plan_hand(
        self, side: int, move: Move, word: float, now: float, end: float, size: float
    ) -> None:
        poses = [(key.at, key.left if side == LEFT else key.right) for key in move.hands]
        used = [(at, name) for at, name in poses if name is not None]
        planned = [_Key(word + at, sized(HANDS[name], size), name != REST) for at, name in used]
        rest_at = end if used else now
        self._keys[side] = [
            *self._passed(side, now),
            *planned,
            _Key(rest_at, HANDS[REST].numbers(), False),
        ]
        self._wags[side] = (word - 0.1, move.wag if used else 0.0)

    def _passed(self, side: int, now: float) -> list[_Key]:
        """The one key in force; everything later belonged to the move that is taken over."""
        return [key for key in self._keys[side] if key.time <= now][-1:]

    def hand(self, side: int, now: float) -> tuple[np.ndarray, bool]:
        """The pose a hand is heading for, and whether it is a gesture."""
        keys = self._keys[side]
        while len(keys) > 1 and keys[1].time <= now:
            keys.pop(0)
        return keys[0].pose, keys[0].is_gesture

    def wag(self, side: int, now: float) -> float:
        start, amount = self._wags[side]
        return float(amount * swell(now, start, 0.8) * np.sin(2 * np.pi * WAG_HZ * now))

    def body(self, now: float) -> np.ndarray:
        """One number for every name in BODY_CHANNELS."""
        self._swells = [one for one in self._swells if one.is_over_at > now]
        total = np.zeros(len(BODY_CHANNELS))
        for one in self._swells:
            amounts = np.array([getattr(one.lean, name) for name in BODY_CHANNELS])
            total += amounts * swell(now, one.start, one.lean.hold) * one.size
        return total


def shaking(now: float) -> float:
    """Where a head shake is in its swing, from -1 to 1."""
    return float(np.sin(2 * np.pi * SHAKE_HZ * now))
