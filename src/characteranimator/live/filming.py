"""The camera of a live character: it goes round to a new place smoothly and never cuts."""

import math

import numpy as np

from characteranimator.config import WIDEST_ANGLE, ViewSettings
from characteranimator.figure.maths import clamp
from characteranimator.figure.proportions import Proportions
from characteranimator.live.spring import Spring
from characteranimator.performance.camera import swayed
from characteranimator.performance.standpoint import FROM_SHOULDERS, LENS, Standpoint, direction

GO_THERE_S = 0.45  # it is nearly there after five times this long
WANDER_S = 3.0
WANDER_GAP_S = (9.0, 16.0)
WANDER_ROUND = 0.45  # radians to each side of the chosen place
WANDER_NEAR = 0.25  # how much larger it may show the character
WIDEST = math.radians(WIDEST_ANGLE)
HALF_LENS = math.tan(math.radians(LENS) / 2)
TINY = 1e-4


class LiveCamera:
    """Call `step` once per frame. Angles are in radians, as in Standpoint."""

    def __init__(self, size: Proportions, fps: int, random: np.random.Generator):
        self._size, self._fps, self._random = size, fps, random
        self._goal = np.zeros(4)  # angle, height, and the lowest and highest part that is shown
        self._place = Spring(GO_THERE_S, fps, self._goal)
        self._wander_goal = np.zeros(3)  # further round, nearer, swaying
        self._wander = Spring(WANDER_S, fps, self._wander_goal)
        self._moves, self._beside_screen, self._next_wander = "still", False, math.inf
        self.angle = 0.0  # where it is now
        self.eye, self.target = np.zeros(3), np.zeros(3)

    def show(self, view: ViewSettings, now: float, *, at_once: bool) -> None:
        """Goes to the place that a view asks for, or is there from the next frame on."""
        self._goal = _place_of(view)
        self._moves, self._beside_screen = view.camera_moves, view.looks_at == "screen"
        self._wander_goal = np.array([0.0, 0.0, float(view.camera_moves != "still")])
        self._next_wander = now + self._random.uniform(*WANDER_GAP_S)
        if at_once:
            self._place = Spring(GO_THERE_S, self._fps, self._goal)
            self._wander = Spring(WANDER_S, self._fps, self._wander_goal)

    def keep_up(self, view: ViewSettings) -> None:
        """Goes on to a place that has moved a little, with everything else as it is."""
        self._goal = _place_of(view)

    def step(self, now: float) -> None:
        if self._moves == "dynamic" and now >= self._next_wander:
            self._next_wander = now + self._random.uniform(*WANDER_GAP_S)
            self._wander_goal = np.array([self._further_round(), self._nearer(), 1.0])
        angle, height, bottom, top = self._place.step(self._goal).tolist()
        further, nearer, sway = self._wander.step(self._wander_goal).tolist()
        self.angle = clamp(angle + further, -WIDEST, WIDEST)
        bottom = top - (top - bottom) / (1 + nearer)
        low, high = self._size.height(np.array([bottom, top])).tolist()
        self.target = np.array([0.0, (low + high) / 2, 0.0])
        gap = direction(self.angle, height) * ((high - low) / 2 / HALF_LENS)
        if sway > TINY:
            gap = swayed(gap[None], np.array([now]), sway)[0]
        self.eye = self.target + gap

    def _further_round(self) -> float:
        """Beside a screen only away from it, or back when there is no room."""
        if not self._beside_screen:
            return self._random.uniform(-WANDER_ROUND, WANDER_ROUND)
        angle = self._goal[0]
        room = min(WANDER_ROUND, WIDEST - abs(angle))
        return math.copysign(self._random.uniform(0, max(room, 0.0)), angle)

    def _nearer(self) -> float:
        return self._random.uniform(0, WANDER_NEAR)


def _place_of(view: ViewSettings) -> np.ndarray:
    angle, height = math.radians(view.bearing), math.radians(view.camera_height)
    part = FROM_SHOULDERS if view.body == "shoulders" else None
    shot = Standpoint(view.body == "full", angle, height, view.camera_zoom).shot(part=part)
    middle = shot.target_from[1]
    half = math.dist(shot.eye_from, shot.target_from) * HALF_LENS
    return np.array([angle, height, middle - half, middle + half])
