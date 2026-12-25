"""Where the character stands, and how the whole body is carried from phrase to phrase."""

from dataclasses import dataclass

import numpy as np

from characteranimator.performance.meaning import find_moments
from characteranimator.performance.plan import Stance, Walk
from characteranimator.performance.speech import Phrase, Speech
from characteranimator.performance.vocabulary import Meaning

RELOCATE_S = 18.0  # shortest time between two crossings to the other side
STILL_S = 7.0  # shortest time between any two changes of place
RESTLESS_S = 20.0  # after this long on one spot they shift anyway
NEAR_Z, FAR_Z = 0.34, -0.12
STEP_CLOSER_M, STEP_BACK_M = 0.24, 0.22
CROSS_X = 0.42
SMALL_SHIFT_X = 0.10
SET_OFF_S = 0.1  # after the phrase begins
MOST_TURN = 0.16
MATTERS = 0.75  # moments below this weight do not move the feet
BEFORE_START_S = -0.6  # already in mid-stride on the first frame
WALK_IN_S = 4.6
WALK_IN_FROM_Z = -4.9
STEP_CLOSER = {Meaning.STRONG, Meaning.WRONG, Meaning.SMALL, Meaning.YOU, Meaning.IDEA}
STEP_BACK = {Meaning.BIG, Meaning.QUESTION, Meaning.ALL, Meaning.SUDDEN, Meaning.WAIT}


@dataclass(frozen=True)
class _Spot:
    x: float
    z: float


def _step(phrase: Phrase) -> float:
    """How far the words ask the body to come nearer (+) or back off (-)."""
    about = {moment.meaning for moment in find_moments(phrase) if moment.weight >= MATTERS}
    if about & STEP_CLOSER:
        return STEP_CLOSER_M
    return -STEP_BACK_M if about & STEP_BACK else 0.0


class Blocking:
    def __init__(self, seed: int, *, roam: float, walk_in: bool):
        """`roam` scales how far from the middle they go; 0 keeps them on the spot."""
        self._random = np.random.default_rng(seed + 2)
        self._roam = roam
        self._walk_in = walk_in

    def walks(self, speech: Speech) -> list[Walk]:
        walks = [Walk(BEFORE_START_S, 0.0, WALK_IN_FROM_Z if self._walk_in else 0.0)]
        moved_at = 0.0
        if self._walk_in:
            walks.append(Walk(BEFORE_START_S, 0.0, 0.0))
            moved_at = WALK_IN_S
        if self._roam <= 0:
            return walks
        crossed_at, here = moved_at, _Spot(0.0, 0.0)
        for phrase in speech.phrases:
            time = phrase.start + SET_OFF_S
            may_cross = time - crossed_at >= RELOCATE_S and time - moved_at >= STILL_S
            if phrase.opens_section and may_cross:
                spot, crossed_at = self._other_side(here), time
            else:
                spot = self._shifted(phrase, here, time - moved_at)
            if spot is None:
                continue
            walks.append(self._walk_to(spot, time))
            here, moved_at = spot, time
        return walks

    def _walk_to(self, spot: _Spot, time: float) -> Walk:
        facing = float(self._random.uniform(-MOST_TURN, MOST_TURN))
        x, z = spot.x * self._roam, spot.z * self._roam
        return Walk(round(time, 3), round(x, 3), round(z, 3), round(facing, 3))

    def _other_side(self, here: _Spot) -> _Spot:
        side = -1.0 if here.x > 0 else 1.0
        return _Spot(side * CROSS_X * float(self._random.uniform(0.7, 1.0)), here.z)

    def _shifted(self, phrase: Phrase, here: _Spot, still_for: float) -> _Spot | None:
        """One step nearer or back when the words ask for it, or a shift after a long stand."""
        step = _step(phrase)
        z = float(np.clip(here.z + step, FAR_Z, NEAR_Z))
        has_reason = step != 0 and abs(z - here.z) >= SMALL_SHIFT_X
        if still_for < (STILL_S if has_reason else RESTLESS_S):
            return None
        shift = float(self._random.uniform(-SMALL_SHIFT_X, SMALL_SHIFT_X))
        return _Spot(here.x * 0.7 + shift, z if has_reason else here.z * 0.4)

    def stances(self, speech: Speech) -> list[Stance]:
        """A new way of standing for every phrase: calm ones open, forceful ones pressing on."""
        stances = [Stance(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)]
        side = 1.0
        for phrase in speech.phrases:
            side = -side if self._random.random() < 0.75 else side
            draw = self._random.uniform
            push = np.clip(phrase.energy - 1.0, -0.4, 0.5)
            stances.append(
                Stance(
                    time=round(max(phrase.start - 0.25, 0.0), 3),
                    forward=round(float(0.09 * push + draw(-0.02, 0.03)), 3),
                    side=round(float(-side * draw(0.0, 0.035)), 3),
                    twist=round(float(side * draw(0.02, 0.12)), 3),
                    hip=round(float(side * draw(0.012, 0.04)), 3),
                    head_turn=round(float(side * draw(-0.02, 0.12)), 3),
                    head_tilt=round(float(-side * draw(-0.01, 0.06)), 3),
                )
            )
        return stances
