"""When a move does what: its telling moment, and every moment while it plays."""

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from characteranimator.figure.maths import ease, smooth_step
from characteranimator.performance.choreography import (
    BODY_S,
    HAND_S,
    SHAKE_HZ,
    SWELL_IN_S,
    SWELL_OUT_S,
    WAG_HZ,
)
from characteranimator.performance.hands import FINGERS, HANDS
from characteranimator.performance.move import BODY_CHANNELS, HandKey, Move
from characteranimator.window.figure_pose import LEFT, RIGHT, ArmPose, FigurePose, pose_figure

FPS = 30
RESTING = "rest"
LEAD_S = 0.25  # at rest before the move begins
ARRIVED_S = 0.35  # how long a hand takes to get to its pose
HELD_S, BACK_S = 0.8, 0.55  # the last pose is held, then the hands go down again
SECOND_WORD_S = 0.9  # comparisons wait for a second word: here it comes this much later
WAG_S = 0.8


@dataclass(frozen=True)
class _Key:
    at: float
    pose: str


class MoveActing:
    """Works out nothing until a picture asks for it."""

    def __init__(self, move: Move):
        self._move = move
        self._keys = {
            LEFT: _in_order(_Key(_when(key), key.left) for key in move.hands if key.left),
            RIGHT: _in_order(_Key(_when(key), key.right) for key in move.hands if key.right),
        }
        times = [_when(key) for key in move.hands] or [lean.at for lean in move.body]
        self._begins = min(times) - LEAD_S
        # The poses that count; many moves end by letting the hands down.
        self._poses = {
            side: [key for key in keys if key.pose != RESTING] for side, keys in self._keys.items()
        }
        telling = [keys[-1].at for keys in self._poses.values() if keys]
        self._told = max(telling or times) + ARRIVED_S
        body_done = [lean.at + SWELL_IN_S + lean.hold for lean in move.body]
        self._ends = max(self._told + HELD_S, *times, *body_done)
        self.seconds = self._ends + BACK_S - self._begins

    @cached_property
    def still(self) -> FigurePose:
        """The moment that tells what the move is: all hands have arrived.

        When they only hang, it is the moment the body does the most.
        """
        held = {
            side: HANDS[keys[-1].pose if keys else RESTING].numbers()
            for side, keys in self._poses.items()
        }
        curves = self._body(self._begins + np.arange(int(self.seconds * FPS)) / FPS)
        i = int((self._told - self._begins) * FPS)
        if not any(self._poses.values()):
            i = int(np.argmax(sum(np.abs(values) for values in curves.values())))
        body = {name: float(values[i]) for name, values in curves.items()}
        return pose_figure(held, {**body, "shake": 0.0})

    @cached_property
    def came_from(self) -> list[ArmPose]:
        """Each arm at the pose before its last one, if there is one."""
        upright = dict.fromkeys(BODY_CHANNELS, 0.0)
        return [
            pose_figure({side: HANDS[keys[-2].pose].numbers()}, upright).arms[side]
            for side, keys in self._poses.items()
            if len(keys) > 1 and keys[-2].pose != keys[-1].pose
        ]

    @property
    def wagging(self) -> tuple[int, ...]:
        """The sides whose hand swings to and fro."""
        return tuple(side for side, keys in self._keys.items() if keys and self._move.wag)

    @property
    def shakes_head(self) -> bool:
        return any(lean.shake for lean in self._move.body)

    def moment(self, seconds: float) -> FigurePose:
        held, body = self._curves
        i = min(int(seconds * FPS), len(held[LEFT]) - 1)
        return pose_figure(
            {side: numbers[i] for side, numbers in held.items()},
            {name: float(values[i]) for name, values in body.items()},
        )

    @cached_property
    def _curves(self) -> tuple[dict[int, np.ndarray], dict[str, np.ndarray]]:
        time = self._begins + np.arange(int(self.seconds * FPS) + 1) / FPS
        body = {name: ease(values, BODY_S, FPS) for name, values in self._body(time).items()}
        body["shake"] = body["shake"] * np.sin(2 * np.pi * SHAKE_HZ * time)
        return {side: self._hand(side, time) for side in (LEFT, RIGHT)}, body

    def _hand(self, side: int, time: np.ndarray) -> np.ndarray:
        down = _Key(self._ends, RESTING)
        keys = [_Key(-np.inf, RESTING), *self._keys[side], down]
        which = np.searchsorted([key.at for key in keys], time, "right") - 1
        hand = ease(np.stack([HANDS[key.pose].numbers() for key in keys])[which], HAND_S, FPS)
        if self._keys[side]:
            swell = _swell(time - self._keys[side][0].at, WAG_S)
            wag = self._move.wag * swell * np.sin(2 * np.pi * WAG_HZ * time)
            hand[:, FINGERS.start] += wag
        return hand

    def _body(self, time: np.ndarray) -> dict[str, np.ndarray]:
        """Each body channel; `shake` is how far the head swings."""
        body = {name: np.zeros(len(time)) for name in BODY_CHANNELS}
        for lean in self._move.body:
            swell = _swell(time - lean.at, lean.hold)
            for name in BODY_CHANNELS:
                body[name] += swell * getattr(lean, name)
        return body


def _when(key: HandKey) -> float:
    return key.at + SECOND_WORD_S * key.on_second


def _swell(since: np.ndarray, hold: float) -> np.ndarray:
    return smooth_step(since / SWELL_IN_S) - smooth_step((since - SWELL_IN_S - hold) / SWELL_OUT_S)


def _in_order(keys: Iterable[_Key]) -> list[_Key]:
    return sorted(keys, key=lambda key: key.at)
