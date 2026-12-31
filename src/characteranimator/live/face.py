"""The face of a live character: mouth, mood, brows, blinks and glances, one frame at a time.

All of it is automatic until a camera sees a face, which then takes over. The mouth goes as far as
the camera or the voice says, whichever is more.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from characteranimator.camera.seen import FaceSeen
from characteranimator.live.camera_face import EYE_SHAPES, FACE_NAMES, CameraFace, Followed
from characteranimator.live.hearing import Heard
from characteranimator.live.spring import Spring
from characteranimator.performance.emphasis import pulse
from characteranimator.performance.face import (
    BLINK_CLOSE_S,
    BLINK_GAP_S,
    BLINK_OPEN_S,
    EYE_JUMP_S,
    MOOD_FADE_S,
    MOUTH_SIZE,
    SILENT,
    both_sides,
    mood_shapes,
    moves_the_lids,
    openness,
)
from characteranimator.performance.face_shapes import fit_to_model
from characteranimator.performance.moods import CALM, MOODS

LETTERS = (SILENT, *MOUTH_SIZE)
MOUTH_S = 0.035
TINY_JUMP_S, GLANCE_GAP_S, GLANCE_S = (0.5, 1.7), (4.0, 9.0), (0.5, 0.95)
LOWER_LIP = 0.45  # how far it goes down at least with a mouth that is fully open
MOOD_BESIDE_CAMERA = 0.3  # of a mood is left when the camera shows the face
# For a model without the shape on the left: another one that comes close, and how much of it.
STAND_INS = {
    "jawOpen": ("mouth_D", 1.0),
    "mouthFunnel": ("mouth_E", 0.8),
    "mouthPucker": ("mouth_F", 0.9),
    "mouthFrownLeft": ("sad", 0.5),
}


@dataclass(frozen=True)
class FaceNow:
    shapes: dict[str, float]  # the model's own shapes
    gaze: np.ndarray  # yaw and pitch away from the camera, radians
    opened: float
    followed: Followed


class LiveFace:
    def __init__(
        self, model_shapes: set[str], fps: int, random: np.random.Generator, has_eye_bones: bool
    ):
        self._random = random
        self._mouth = Spring(MOUTH_S, fps, np.eye(len(LETTERS))[0], stages=1)
        self._mood = CALM
        self._strengths = Spring(MOOD_FADE_S, fps, self._mood_goal(), stages=1)
        self._gaze = Spring(EYE_JUMP_S, fps, np.zeros(2), stages=1)
        self._gaze_goal, self._next_jump = np.zeros(2), 0.0
        self._glance, self._glance_ends, self._next_glance = np.zeros(2), 0.0, 5.0
        self._blink_at, self._next_blink = -1.0, 1.4
        self._fit = _ShapeFitter(_everything_asked_for(), model_shapes)
        self.camera = CameraFace(fps)
        followed = FACE_NAMES if has_eye_bones else (*FACE_NAMES, *EYE_SHAPES)
        self._fit_followed = _ShapeFitter(followed, model_shapes, STAND_INS)

    def set_mood(self, mood: str) -> None:
        """Raises ValueError for a mood that does not exist."""
        if mood not in MOODS:
            raise ValueError(f"unknown mood: {mood}")
        self._mood = mood

    def act(self, now: float, heard: Heard, brow: float, seen: FaceSeen | None) -> FaceNow:
        goal = np.array([heard.mouth.get(letter, 0.0) for letter in LETTERS])
        shares = self._mouth.step(goal / goal.sum())
        voice = 0.72 + 0.33 * heard.level
        mouth = {
            letter: float(share) * MOUTH_SIZE[letter] * voice
            for letter, share in zip(LETTERS[1:], shares[1:], strict=True)
        }
        opened = min(1.0, openness(mouth))
        asked = {f"mouth_{letter}": amount for letter, amount in mouth.items()}
        followed = self.camera.step(seen, opened)
        mood_share = 1 - (1 - MOOD_BESIDE_CAMERA) * followed.share
        strengths = self._strengths.step(self._mood_goal()) * mood_share
        for mood, strength in zip(MOODS, strengths.tolist(), strict=True):
            if strength > 1e-3:
                for name, amount in mood_shapes(mood, strength, opened, brow):
                    for one in both_sides(name):
                        asked[one] = asked.get(one, 0.0) + amount
        gaze = self._look(now) * (1 - followed.share) + followed.gaze
        self._blink(asked, now, followed)
        shapes = self._fit.shapes(asked)
        if followed.share:
            self._add_followed(shapes, followed, max(opened, followed.opened))
        return FaceNow(shapes, gaze, max(opened, followed.opened), followed)

    def _add_followed(self, shapes: dict[str, float], followed: Followed, opened: float) -> None:
        amounts = dict(followed.shapes)
        for name in both_sides("mouthLowerDown*"):
            amounts[name] = max(amounts[name], LOWER_LIP * opened * followed.share)
        for name in filter(moves_the_lids, amounts):
            amounts[name] *= 1 - followed.blinks[_blink_beside(name)]
        for name, amount in self._fit_followed.shapes(amounts).items():
            own = shapes.get(name, 0.0)
            is_mouth = name.startswith(("mouth", "jaw"))
            shapes[name] = max(own, amount) if is_mouth else min(1.0, own + amount)

    def _mood_goal(self) -> np.ndarray:
        return np.array([float(mood == self._mood) for mood in MOODS])

    def _look(self, now: float) -> np.ndarray:
        """Tiny jumps all the time, and now and then a glance away, which begins with a blink."""
        draw = self._random.uniform
        if now >= self._next_jump:
            self._gaze_goal = np.array([draw(-0.022, 0.022), draw(-0.014, 0.014)])
            self._next_jump = now + draw(*TINY_JUMP_S)
        if now >= self._next_glance:
            aside = self._random.choice([-1, 1]) * draw(0.16, 0.3)
            self._glance = np.array([aside, draw(-0.05, 0.12)])
            self._glance_ends = now + draw(*GLANCE_S)
            self._next_glance = self._glance_ends + draw(*GLANCE_GAP_S)
            self._next_blink = now
        glance = self._glance if now < self._glance_ends else 0.0
        return self._gaze.step(self._gaze_goal + glance)

    def _blink(self, asked: dict[str, float], now: float, followed: Followed) -> None:
        if now >= self._next_blink:
            self._blink_at = now
            self._next_blink = now + self._random.uniform(*BLINK_GAP_S)
        automatic = float(pulse(now, self._blink_at, BLINK_CLOSE_S, BLINK_OPEN_S))
        shut = {
            one: automatic * (1 - followed.share) + seen for one, seen in followed.blinks.items()
        }
        for name in filter(moves_the_lids, asked):
            asked[name] *= 1 - shut[_blink_beside(name)]
        for one, amount in shut.items():
            asked[one] = asked.get(one, 0.0) + amount


def _blink_beside(name: str) -> str:
    """The blink of the same eye as another shape of the lids."""
    return "eyeBlinkLeft" if name.endswith("Left") else "eyeBlinkRight"


class _ShapeFitter:
    """Works out once which of the model's shapes stand for each asked one, then only adds up."""

    def __init__(
        self,
        names: Iterable[str],
        model_shapes: set[str],
        stand_ins: Mapping[str, tuple[str, float]] = MappingProxyType({}),
    ):
        self._names = sorted(names)
        alone = dict(zip(self._names, np.eye(len(self._names)), strict=True))
        for name, (other, amount) in stand_ins.items():
            if not fit_to_model({name: alone[name]}, model_shapes):
                alone[other] = alone.pop(name) * amount
        fitted = fit_to_model(alone, model_shapes)
        self._own = list(fitted)
        self._shares = np.array([fitted[name] for name in self._own])

    def shapes(self, asked: dict[str, float]) -> dict[str, float]:
        if not self._own:
            return {}
        amounts = np.array([asked.get(name, 0.0) for name in self._names])
        return dict(zip(self._own, np.clip(self._shares @ amounts, 0, 1).tolist(), strict=True))


def _everything_asked_for() -> set[str]:
    moods = {
        one
        for mood in MOODS
        for name, _amount in mood_shapes(mood, 1.0, 0.0, 1.0)
        for one in both_sides(name)
    }
    return moods | {f"mouth_{letter}" for letter in MOUTH_SIZE} | set(both_sides("eyeBlink*"))
