"""What the hands do between moves: they let go when there is time, and idle ones hang down."""

from dataclasses import dataclass

import numpy as np

from characteranimator.performance.moves import RELAXED, Move
from characteranimator.performance.plan import PlannedMove, Relax

HOLD_S = (0.9, 1.7)  # how long the last pose of a move is held
RELAX_WORTHWHILE_S = 1.0
JUST_BEFORE_S = 0.02
AT_REST = "rest"
HANDS_JOINED = ("clasp", "clasp")


@dataclass(frozen=True)
class TimedMove:
    planned: PlannedMove
    move: Move
    begins: float
    ends: float

    def uses(self) -> tuple[bool, bool]:
        """Whether it moves the left and the right hand."""
        move = self.move.mirrored() if self.planned.mirrored else self.move
        return any(key.left for key in move.hands), any(key.right for key in move.hands)


class Resting:
    def __init__(self, random: np.random.Generator):
        self._random = random
        self._stance = RELAXED[0]

    def between(self, moves: list[TimedMove], duration: float) -> list[Relax]:
        relaxes = [Relax(0.0, *self._stance)]
        if not moves:
            return relaxes
        up = (False, False)  # hands still held up by the moves so far
        for timed, following in zip(moves, [*moves[1:], None], strict=True):
            up = tuple(a or b for a, b in zip(up, timed.uses(), strict=True))
            at = timed.ends + self._random.uniform(*HOLD_S)
            if following is None:
                relaxes.append(Relax(round(min(at, duration), 3), *RELAXED[0]))
            elif following.begins - at >= RELAX_WORTHWHILE_S:
                self._stance = self._another_stance()
                relaxes.append(Relax(round(at, 3), *self._stance))
                up = (self._stance == HANDS_JOINED,) * 2  # they cannot part one at a time
            elif any(a and not b for a, b in zip(up, following.uses(), strict=True)):
                relaxes.append(self._drop_idle(up, following))
                up = following.uses()
        return relaxes

    def _another_stance(self) -> tuple[str, str]:
        others = [stance for stance in RELAXED if stance != self._stance]
        return others[self._random.integers(len(others))]

    def _drop_idle(self, up: tuple[bool, bool], following: TimedMove) -> Relax:
        """A hand the next move does not use would hang in the air, so it goes down with it."""
        left, right = (
            AT_REST if raised else name for raised, name in zip(up, self._stance, strict=True)
        )
        self._stance = (left, right)
        return Relax(round(following.begins - JUST_BEFORE_S, 3), left, right)
