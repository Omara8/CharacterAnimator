"""Carries out the planned shots: where the camera is on every frame."""

from dataclasses import dataclass

import numpy as np

from characteranimator.figure.maths import ease
from characteranimator.figure.proportions import Proportions
from characteranimator.performance.plan import Plan, Shot

FOLLOW_S = 0.35
HAND_HELD_M = 0.006
SWAY_ROUND, SWAY_ROUND_S = 0.06, 19.0  # radians to each side, and how long there and back takes
SWAY_NEAR, SWAY_NEAR_S = 0.05, 27.0  # how much nearer it comes, as a share of the distance


@dataclass(frozen=True)
class CameraPath:
    eye: np.ndarray
    target: np.ndarray
    lens: np.ndarray


def _progress(time: np.ndarray, start: float, end: float) -> np.ndarray:
    share = np.clip((time - start) / max(end - start, 1e-6), 0, 1)
    return share * 0.7 + 0.3 * share * share * (3 - 2 * share)


def _between(start: tuple, end: tuple, share: np.ndarray) -> np.ndarray:
    a, b = np.array(start, float), np.array(end, float)
    return a + (b - a) * share[:, None]


def film(plan: Plan, root: np.ndarray, size: Proportions) -> CameraPath:
    """`root` is where the body is, on the ground, per frame."""
    time = np.arange(plan.frames) / plan.fps
    eye, target = np.zeros((plan.frames, 3)), np.zeros((plan.frames, 3))
    lens = np.zeros(plan.frames)
    centre = ease(root, FOLLOW_S, plan.fps)
    ends = [shot.time for shot in plan.shots[1:]] + [plan.duration]
    for shot, end in zip(plan.shots, ends, strict=True):
        during = (time >= shot.time) & (time <= end)
        share = _progress(time[during], shot.time, end)
        lens[during] = shot.lens_from + (shot.lens_to - shot.lens_from) * share
        base = centre[during] if shot.follows else 0.0
        framed = _reframed(
            _between(shot.eye_from, shot.eye_to, share),
            _between(shot.target_from, shot.target_to, share),
            lens[during],
            size,
        )
        gap = swayed(framed[0] - framed[1], time[during], shot.sway)
        eye[during], target[during] = framed[1] + gap + base, framed[1] + base
    if _is_filmed(plan.shots):
        drift = np.stack(
            [np.sin(1.3 * time), np.sin(1.07 * time + 1), np.zeros(plan.frames)], axis=1
        )
        eye += drift * HAND_HELD_M
    return CameraPath(eye, target, lens)


def swayed(gap: np.ndarray, time: np.ndarray, amount: float) -> np.ndarray:
    """The way from the target to the eye, one row per moment, for a camera that floats about."""
    if not amount:
        return gap
    turn = amount * SWAY_ROUND * np.sin(2 * np.pi * time / SWAY_ROUND_S)
    near = 1 - amount * SWAY_NEAR * (1 - np.cos(2 * np.pi * time / SWAY_NEAR_S)) / 2
    x, y, z = gap.T
    cos, sin = np.cos(turn), np.sin(turn)
    return np.stack([x * cos + z * sin, y, z * cos - x * sin], axis=1) * near[:, None]


def _reframed(
    eye: np.ndarray, target: np.ndarray, lens: np.ndarray, size: Proportions
) -> tuple[np.ndarray, np.ndarray]:
    """Move the camera so the same body parts sit at the edges of the picture on any body."""
    gap = eye - target
    half = np.linalg.norm(gap, axis=1) * np.tan(np.radians(lens) / 2)
    bottom, top = size.height(target[:, 1] - half), size.height(target[:, 1] + half)
    middle = target.copy()
    middle[:, 1] = (bottom + top) / 2
    return middle + gap * ((top - bottom) / 2 / half)[:, None], middle


def _is_filmed(shots: list[Shot]) -> bool:
    return any(shot.follows for shot in shots)
