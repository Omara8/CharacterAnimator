"""Where a live character looks: into its camera, or at a screen with glances into the camera."""

import math

import numpy as np

from characteranimator.config import ViewSettings
from characteranimator.figure.maths import clamp
from characteranimator.figure.proportions import Proportions
from characteranimator.live.spring import Spring
from characteranimator.performance.choreography import HEAD_AIM_S, MOST_HEAD_TURN
from characteranimator.performance.looking import between, screen_spot
from characteranimator.performance.turning import chest_turn

EYES_GO_S = 0.10
CHEST_S = 0.6
GLANCE_S, GLANCE_GAP_S = (1.1, 2.0), (7.0, 14.0)
STRESSED_GAP_S = 4.0  # shortest time from a glance to one that a stressed word brings
STRESSED_CHANCE = 0.5


class Looking:
    """Call `step` once per frame."""

    def __init__(self, size: Proportions, fps: int, random: np.random.Generator):
        self._fps, self._random, self._screen = fps, random, screen_spot(size)
        self._at_screen = False
        self._glance_ends, self._next_glance = -math.inf, 0.0
        self._share, self._aim, self._chest = (
            Spring(seconds, fps, np.zeros(1)) for seconds in (EYES_GO_S, HEAD_AIM_S, CHEST_S)
        )
        self._is_new = True
        self.spot = np.zeros(3)  # what is looked at
        self.head_aim = self.chest = 0.0

    def show(self, view: ViewSettings, now: float, *, at_once: bool) -> None:
        self._at_screen = view.looks_at == "screen"
        self._glance_ends = -math.inf
        self._next_glance = now + self._random.uniform(*GLANCE_GAP_S)
        self._is_new = self._is_new or at_once

    def step(
        self, now: float, eye: np.ndarray, angle: float, is_stressed: bool, led: float
    ) -> None:
        """`eye` and `angle` are the camera's. `led` is how far a seen face leads the head: the
        glances are left to that face."""
        share = 1.0
        if self._at_screen:
            share = float(self._glances(now, is_stressed)) * (1 - led)
        chest = 0.0 if self._at_screen else chest_turn(angle)
        if self._is_new:
            self._share = Spring(EYES_GO_S, self._fps, np.array([share]))
            self._chest = Spring(CHEST_S, self._fps, np.array([chest]))
        self.spot = between(self._screen, eye, self._share.step(np.array([share])))
        aim = clamp(math.atan2(self.spot[0], self.spot[2]), -MOST_HEAD_TURN, MOST_HEAD_TURN)
        if self._is_new:
            self._aim, self._is_new = Spring(HEAD_AIM_S, self._fps, np.array([aim])), False
        self.head_aim = float(self._aim.step(np.array([aim]))[0])
        self.chest = float(self._chest.step(np.array([chest]))[0])

    def _glances(self, now: float, is_stressed: bool) -> bool:
        if now < self._glance_ends:
            return True
        is_due = now >= self._next_glance
        if is_stressed and now - self._glance_ends >= STRESSED_GAP_S:
            is_due = is_due or self._random.random() < STRESSED_CHANCE
        if is_due:
            self._glance_ends = now + self._random.uniform(*GLANCE_S)
            self._next_glance = self._glance_ends + self._random.uniform(*GLANCE_GAP_S)
        return is_due
