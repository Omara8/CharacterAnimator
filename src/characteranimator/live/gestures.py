"""Chooses the moves of a live character: what was asked for, and small ones on stressed words."""

import numpy as np

from characteranimator.live.moves import MovePlayer
from characteranimator.performance.moves import MOVE_GROUPS

SMALL_MOVES = tuple(move.name for move in MOVE_GROUPS["Small movements"])
SMALL_MOVE_GAP_S = (1.2, 3.5)
FIRST_SMALL_MOVE_S = 1.0


class Gestures:
    def __init__(self, player: MovePlayer, random: np.random.Generator):
        self._player, self._random = player, random
        self._next_small_move = FIRST_SMALL_MOVE_S

    def play(self, move: str, now: float) -> None:
        """Takes over from the move going on. Raises ValueError when there is no such move."""
        self._player.start(move, now)

    def make_way(self, now: float, until: float) -> None:
        """An animation of the character's own file was asked for."""
        self._player.rest_until(now, until)

    def beat(self, level: float, now: float) -> None:
        """Now and then a small move on a stressed word, never during another move."""
        if now < self._next_small_move or self._player.is_busy(now):
            return
        name = SMALL_MOVES[self._random.integers(len(SMALL_MOVES))]
        mirrored = bool(self._random.random() < 0.5)
        self._player.start(name, now, 0.75 + 0.35 * level, mirrored=mirrored)
        self._next_small_move = now + self._random.uniform(*SMALL_MOVE_GAP_S)
