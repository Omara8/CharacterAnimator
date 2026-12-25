"""Turns the chest towards the camera that is on air, under everything else the body does."""

from dataclasses import replace

import numpy as np

from characteranimator.performance.blocking import Blocking
from characteranimator.performance.plan import Stance, Walk
from characteranimator.performance.shots import CameraCrew
from characteranimator.performance.speech import Speech

CHEST_TURN = 0.45  # how much of the way to a camera the chest turns; the head does the rest
MOST_CHEST_TURN = 0.4  # radians; the feet stay where they are
STANCE_TWIST_KEPT = 0.4


def chest_turn(angle: float) -> float:
    return float(np.clip(angle * CHEST_TURN, -MOST_CHEST_TURN, MOST_CHEST_TURN))


class TurningBlocking:
    def __init__(self, blocking: Blocking, crew: CameraCrew, *, is_planted: bool):
        """`is_planted` also keeps the hips still, for someone filmed from the chest up."""
        self._blocking, self._crew, self._is_planted = blocking, crew, is_planted

    def walks(self, speech: Speech) -> list[Walk]:
        return self._blocking.walks(speech)

    def stances(self, speech: Speech) -> list[Stance]:
        on_air = self._crew.on_air(speech)
        times = [change.time for change in on_air]
        turned = []
        for stance, start in zip(
            self._blocking.stances(speech), [0.0, *(p.start for p in speech.phrases)], strict=True
        ):
            angle = on_air[int(np.searchsorted(times, start, "right")) - 1].standpoint.angle
            twist = stance.twist * STANCE_TWIST_KEPT + chest_turn(angle)
            hip = 0.0 if self._is_planted else stance.hip
            turned.append(replace(stance, twist=round(twist, 3), hip=hip))
        return turned
