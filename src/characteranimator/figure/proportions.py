"""Measures a character, so moves made for one body fit another."""

from dataclasses import dataclass

import numpy as np

from characteranimator.figure.meshes import Part
from characteranimator.figure.skeleton import SIDES, Skeleton

# The body the moves, steps and shots were designed on. Metres.
MODEL_HEIGHT = 1.81
MODEL_ARM = 0.577
MODEL_LEG = 0.775
MODEL_EYES = np.array([0.0, 0.066, 0.112])  # from the head bone
MODEL_LANDMARKS = (0.0, 0.898, 1.404, 1.622, MODEL_HEIGHT)  # ground, hips, shoulders, eyes, top
MODEL_FOOT = (-0.062, 0.214)
MODEL_THIGH, MODEL_SHIN = 0.0892, 0.0620
MODEL_TORSO = (0.176, 0.158, 0.170)
BLINKS = ("eyeblinkleft", "eyeblinkright", "blinkleft", "blinkright", "blink", "eyesclosed")
FEWEST_POINTS = 20


@dataclass(frozen=True)
class Proportions:
    """Scales compare with the body the moves were designed on; lengths are in metres."""

    arm: float
    leg: float
    head: float
    eyes: np.ndarray  # middle of the eyes, from the head bone
    landmarks: tuple[float, ...]  # heights of ground, hips, shoulders, eyes, top
    foot_back: float  # ends of the sole, from the ankle
    foot_front: float
    thigh: float  # how thick, bone to skin
    shin: float
    torso_width: float  # half the width
    torso_depth: float  # half the depth
    torso_front: float  # chest surface, ahead of the spine

    def height(self, y: np.ndarray) -> np.ndarray:
        """The height on this body that matches a height on the original one."""
        inside = np.interp(y, MODEL_LANDMARKS, self.landmarks)
        above = np.maximum(np.subtract(y, MODEL_LANDMARKS[-1]), 0)
        return inside + above + np.minimum(y, 0)


def _length(skeleton: Skeleton, *bones: str) -> float:
    points = np.array([skeleton.at(bone) for bone in bones])
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())


class _Tape:
    """Gathers the points that follow a bone."""

    def __init__(self, skeleton: Skeleton, parts: list[Part]):
        self._skeleton = skeleton
        self.points = np.vstack([part.position for part in parts])
        self._bone = np.concatenate([part.main_bone() for part in parts])

    def on(self, *bones: str) -> np.ndarray:
        wanted = [self._skeleton.index[b] for b in bones if self._skeleton.has(b)]
        return self.points[np.isin(self._bone, wanted)]

    def thickness(self, start: str, end: str, otherwise: float) -> float:
        """Typical distance from a limb's bone to its skin."""
        points = self.on(start)
        if len(points) < FEWEST_POINTS:
            return otherwise
        a, b = self._skeleton.at(start), self._skeleton.at(end)
        along = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        away = points - a
        return float(np.median(np.linalg.norm(away - (away @ along)[:, None] * along, axis=1)))


def _eyes(skeleton: Skeleton, parts: list[Part], tape: _Tape) -> np.ndarray:
    """From the eye bones, else from what moves in a blink, else from the size of the head."""
    head = skeleton.at("Head")
    if skeleton.has("LeftEye") and skeleton.has("RightEye"):
        return (skeleton.at("LeftEye") + skeleton.at("RightEye")) / 2 - head
    blinking = [
        part.position[shape.rows]
        for part in parts
        for name, shape in part.shapes.items()
        if name.lower().replace("_", "") in BLINKS and len(shape.rows)
    ]
    if blinking:
        points = np.vstack(blinking)
        return np.array([0, points[:, 1].mean() - head[1], points[:, 2].max() - head[2] - 0.01])
    points = tape.on("Head")
    if len(points) < FEWEST_POINTS:
        return MODEL_EYES
    top, front = np.percentile(points[:, 1], 95), np.percentile(points[:, 2], 95)
    return np.array([0, (top - head[1]) * 0.45, max(front - head[2], 0.02)])


def _foot(skeleton: Skeleton, tape: _Tape, leg: float) -> tuple[float, float]:
    ends = []
    for side in SIDES:
        points = tape.on(f"{side}Foot", f"{side}Toes")
        if len(points) >= FEWEST_POINTS:
            ahead = points[:, 2] - skeleton.at(f"{side}Foot")[2]
            ends.append((float(ahead.min()), float(ahead.max())))
    if not ends:
        return MODEL_FOOT[0] * leg, MODEL_FOOT[1] * leg
    back, front = np.mean(ends, axis=0)
    return float(back), float(front)


def _torso(skeleton: Skeleton, tape: _Tape, scale: float) -> tuple[float, float, float]:
    points = tape.on("Spine", "Chest")
    if len(points) < FEWEST_POINTS:
        return tuple(size * scale for size in MODEL_TORSO)
    back, front = np.percentile(points[:, 2], [3, 97]) - skeleton.at("Spine")[2]
    width = np.percentile(np.abs(points[:, 0]), 97)
    return float(width), float(front - back) / 2, float(front)


def measure(skeleton: Skeleton, parts: list[Part]) -> Proportions:
    tape = _Tape(skeleton, parts)
    arm = _length(skeleton, "LeftUpperArm", "LeftLowerArm", "LeftHand") / MODEL_ARM
    leg = _length(skeleton, "LeftUpperLeg", "LeftLowerLeg", "LeftFoot") / MODEL_LEG
    eyes = _eyes(skeleton, parts, tape)
    heights = (
        0.0,
        skeleton.at("Hips")[1],
        (skeleton.at("LeftUpperArm")[1] + skeleton.at("RightUpperArm")[1]) / 2,
        skeleton.at("Head")[1] + eyes[1],
        tape.points[:, 1].max(),
    )
    back, front = _foot(skeleton, tape, leg)
    width, depth, chest = _torso(skeleton, tape, float(heights[2]) / MODEL_LANDMARKS[2])
    return Proportions(
        arm=arm,
        leg=leg,
        head=float(np.linalg.norm(eyes) / np.linalg.norm(MODEL_EYES)),
        eyes=eyes,
        landmarks=tuple(float(y) for y in np.maximum.accumulate(heights)),
        foot_back=back,
        foot_front=front,
        thigh=tape.thickness("LeftUpperLeg", "LeftLowerLeg", MODEL_THIGH * leg),
        shin=tape.thickness("LeftLowerLeg", "LeftFoot", MODEL_SHIN * leg),
        torso_width=width,
        torso_depth=depth,
        torso_front=chest,
    )
