"""Chooses the moves of a live character: what was asked for, then what is meant, then beats."""

import numpy as np

from characteranimator.live.moves import MovePlayer
from characteranimator.performance.choosing import MoveChooser, Room
from characteranimator.performance.cues import BEAT_WEIGHT
from characteranimator.performance.meaning import Moment
from characteranimator.performance.moves import MOVE_GROUPS

SMALL_MOVES = tuple(move.name for move in MOVE_GROUPS["Small movements"])
SMALL_MOVE_GAP_S = (1.2, 3.5)
FIRST_SMALL_MOVE_S = 1.0
ASKED_FOR = np.inf
ANY_TIME = Room(-np.inf, np.inf)


class Gestures:
    """A move only gives way to a weightier one."""

    def __init__(self, player: MovePlayer, random: np.random.Generator):
        self._player, self._random = player, random
        self._chooser = MoveChooser(random)
        self._weight = 0.0  # of the move that was started last
        self._next_small_move = FIRST_SMALL_MOVE_S

    def play(self, move: str, now: float) -> None:
        """Raises ValueError when there is no such move."""
        self._player.start(move, now)
        self._weight = ASKED_FOR

    def make_way(self, now: float, until: float) -> None:
        """An animation of the character's own file was asked for."""
        self._player.rest_until(now, until)
        self._weight = ASKED_FOR

    def act_out(self, moments: tuple[Moment, ...], now: float) -> None:
        """The weightiest of them that has a move which was not seen lately."""
        for moment in sorted(moments, key=lambda one: -one.weight):
            if not self._is_free_for(moment.weight, now):
                return
            current = Moment(moment.meaning, now, moment.weight, moment.word, None, moment.subject)
            if move := self._chooser.choose(current, ANY_TIME):
                self._chooser.remember(current, move)
                self._player.start(move.name, now, mirrored=self._chooser.next_side())
                self._weight = moment.weight
                return

    def beat(self, level: float, now: float) -> None:
        """Now and then a small move on a stressed word."""
        if now < self._next_small_move or not self._is_free_for(BEAT_WEIGHT, now):
            return
        name = SMALL_MOVES[self._random.integers(len(SMALL_MOVES))]
        mirrored = bool(self._random.random() < 0.5)
        self._player.start(name, now, 0.75 + 0.35 * level, mirrored=mirrored)
        self._weight = BEAT_WEIGHT
        self._next_small_move = now + self._random.uniform(*SMALL_MOVE_GAP_S)

    def _is_free_for(self, weight: float, now: float) -> bool:
        return weight > self._weight or not self._player.is_busy(now)
