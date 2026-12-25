"""Chooses a move for every moment, so that nothing overlaps and nothing repeats too soon."""

from collections import Counter, deque
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from characteranimator.performance.cues import Cue, pick_cues
from characteranimator.performance.meaning import Moment
from characteranimator.performance.moves import ARRIVE, MOVES, Move
from characteranimator.performance.plan import PlannedMove, Relax
from characteranimator.performance.resting import Resting, TimedMove
from characteranimator.performance.speech import Speech

SETTLE_S = 0.55  # time a finished move needs before the next may begin
REMEMBERED_MOVES = 9
SUBJECT_REMEMBERED_S = 60.0  # the same words do not get the same move again within this time
CHANGE_SIDE_CHANCE = 0.7
SIZE_RANGE = (0.82, 1.18)


@dataclass(frozen=True)
class Room:
    """A stretch of time, such as the free time a move has to fit in."""

    start: float
    end: float

    def __contains__(self, time: float) -> bool:
        return self.start <= time <= self.end

    def fits(self, move: Move, moment: Moment) -> bool:
        begins, ends = begin_and_end(move, moment)
        return begins >= self.start and ends <= self.end


def begin_and_end(move: Move, moment: Moment) -> tuple[float, float]:
    """When the hands first set off for a move, and when they head for its last pose."""
    times = [(moment.end if key.on_second else moment.time) + key.at for key in move.hands]
    return min(times), max(times)


class MoveChooser:
    """Picks the least used fitting move, never one used lately or lately for the same words."""

    def __init__(self, random: np.random.Generator):
        self._random = random
        self._recent: deque[str] = deque(maxlen=REMEMBERED_MOVES)
        self._times_used: Counter[str] = Counter()
        self._used_for: dict[tuple[str, str], float] = {}  # (words, move) -> when
        self._mirror = False

    def choose(self, moment: Moment, room: Room) -> Move | None:
        options = [
            move
            for move in MOVES
            if moment.meaning in move.meanings
            and (moment.second is not None or not move.needs_second)
            and move.name not in self._recent
            and not self._was_used_for(moment, move)
            and room.fits(move, moment)
        ]
        rarest = min((self._times_used[move.name] for move in options), default=0)
        options = [move for move in options if self._times_used[move.name] == rarest]
        return options[self._random.integers(len(options))] if options else None

    def _was_used_for(self, moment: Moment, move: Move) -> bool:
        used = self._used_for.get((moment.subject, move.name), -np.inf)
        return moment.time - used < SUBJECT_REMEMBERED_S

    def remember(self, moment: Moment, move: Move) -> None:
        self._recent.append(move.name)
        self._times_used[move.name] += 1
        self._used_for[moment.subject, move.name] = moment.time

    def next_side(self) -> bool:
        """True to use the mirrored version. Mostly the other side from last time."""
        if self._random.random() < CHANGE_SIDE_CHANCE:
            self._mirror = not self._mirror
        return self._mirror


def _size(speech: Speech, cue: Cue) -> float:
    """Louder words in stronger phrases get bigger moves."""
    loud = speech.loudness_during(cue.phrase.word_at(cue.moment.time))
    return float(np.clip(0.55 + 0.35 * loud + 0.25 * cue.phrase.energy, *SIZE_RANGE))


class GesturePlanner:
    def __init__(self, seed: int):
        self._seed = seed

    def plan(
        self, speech: Speech, taken: Sequence[Room] = ()
    ) -> tuple[list[PlannedMove], list[Relax]]:
        """`taken` are the times when an animation of the character's own file plays."""
        cues = [cue for cue in pick_cues(speech) if not any(cue.moment.time in t for t in taken)]
        chooser = MoveChooser(np.random.default_rng(self._seed))
        chosen = self._choose_moves(speech, cues, chooser)
        resting = Resting(np.random.default_rng(self._seed + 1))
        return [timed.planned for timed in chosen], resting.between(chosen, speech.duration)

    @staticmethod
    def _choose_moves(speech: Speech, cues: list[Cue], chooser: MoveChooser) -> list[TimedMove]:
        chosen: list[TimedMove] = []
        free_from = 0.0
        for index, cue in enumerate(cues):
            room = Room(free_from, _must_end(cues, index))
            move = cue.move or chooser.choose(cue.moment, room)
            if move is None:
                continue
            begins, ends = begin_and_end(move, cue.moment)
            if chosen and begins < free_from:  # two tags too close together
                continue
            chooser.remember(cue.moment, move)
            planned = PlannedMove(
                name=move.name,
                time=round(cue.moment.time, 3),
                second=None if cue.moment.second is None else round(cue.moment.second, 3),
                size=round(_size(speech, cue), 2),
                mirrored=chooser.next_side(),
                word=cue.moment.word,
                reason=str(cue.moment.meaning),
            )
            chosen.append(TimedMove(planned, move, begins, ends))
            free_from = ends + SETTLE_S
        return chosen


def _must_end(cues: list[Cue], index: int) -> float:
    """A move has to be over in time for the next moment's hands to set off."""
    if index + 1 == len(cues):
        return np.inf
    following = cues[index + 1]
    if following.move:
        return begin_and_end(following.move, following.moment)[0] - SETTLE_S
    return following.moment.time + ARRIVE - SETTLE_S
