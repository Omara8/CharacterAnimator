"""Turns the plan into smooth curves for the whole body: hands, torso, head and feet."""

from dataclasses import dataclass

import numpy as np

from characteranimator.figure.maths import ease, smooth_step
from characteranimator.performance.camera import CameraPath
from characteranimator.performance.face import FaceCurves
from characteranimator.performance.footsteps import LEFT, RIGHT, GroundPlan
from characteranimator.performance.hands import (
    BY_FACE,
    FINGERS,
    HANDS,
    PALM,
    PLACE,
    HandPose,
)
from characteranimator.performance.mood_bearing import bearing_curves
from characteranimator.performance.moves import BODY_CHANNELS, Move, move_named
from characteranimator.performance.plan import Plan, PlannedMove

HAND_S = 0.095
BODY_S = 0.10
STANCE_S = 0.35
HEAD_AIM_S = 0.14
HANDS_MEET_M, HANDS_PASS_M = 0.06, 0.18  # how near counts as meeting; room to pass
SWELL_IN_S, SWELL_OUT_S = 0.12, 0.35
SHAKE_HZ, WAG_HZ = 2.1, 2.1
SIZE_CENTRE = np.array([0.22, -0.28, 0.28])  # moves grow and shrink around this spot
BREATHS_PER_SECOND = 0.24
MOST_HEAD_TURN = 0.75
STANCE_CHANNELS = ("forward", "side", "twist", "hip", "head_turn", "head_tilt")


@dataclass(frozen=True)
class Choreography:
    """One row per frame. `body` holds a curve for every name in BODY_CHANNELS."""

    fps: int
    hands: dict[int, np.ndarray]
    body: dict[str, np.ndarray]
    head_aim: np.ndarray  # turning towards what is looked at, radians
    looked_at: np.ndarray  # the spot the eyes are on
    breath: np.ndarray
    ground: GroundPlan
    camera: CameraPath
    face: FaceCurves
    stride: np.ndarray  # how far the left foot is ahead of the right, metres
    jaw: np.ndarray  # how far to drop a jaw bone, 0 to 1

    def __len__(self) -> int:
        return len(self.breath)


def sized(pose: HandPose, size: float) -> np.ndarray:
    numbers = pose.numbers()
    if not (pose.by_face or pose.touching):
        numbers[PLACE] = SIZE_CENTRE + (numbers[PLACE] - SIZE_CENTRE) * size
    return numbers


def swell(time: np.ndarray, start: float, hold: float) -> np.ndarray:
    """0 to 1 at `start`, back to 0 after `hold` seconds."""
    rise = smooth_step((time - start) / SWELL_IN_S)
    fall = smooth_step((time - start - SWELL_IN_S - hold) / SWELL_OUT_S)
    return rise - fall


def _oriented(planned: PlannedMove) -> Move:
    move = move_named(planned.name)
    if move is None:
        raise ValueError(f"the plan uses an unknown move: {planned.name}")
    return move.mirrored() if planned.mirrored else move


def _kept_apart(hands: dict[int, np.ndarray]) -> dict[int, np.ndarray]:
    """Where the hands would pass through each other, the left goes over and the right under."""
    left, right = hands[LEFT][:, PLACE], hands[RIGHT][:, PLACE]
    gap = left - right * [-1, 1, 1]  # `x` is measured outwards on both sides
    nearness = np.exp(-0.5 * (np.linalg.norm(gap, axis=1) / HANDS_MEET_M) ** 2)
    left[:, 1] += nearness * HANDS_PASS_M / 2
    right[:, 1] -= nearness * HANDS_PASS_M / 2
    return hands


class Choreographer:
    def __init__(
        self,
        plan: Plan,
        ground: GroundPlan,
        camera: CameraPath,
        face: FaceCurves,
        looked_at: np.ndarray,
    ):
        """`looked_at` is the spot the character looks at, one row per frame."""
        self._plan, self._ground, self._camera, self._face = plan, ground, camera, face
        self._looked_at = looked_at
        self._time = np.arange(plan.frames) / plan.fps
        self._random = np.random.default_rng(plan.seed + 5)
        self._moves = [(planned, _oriented(planned)) for planned in plan.moves]

    def compose(self, nod: np.ndarray, *, has_mouth_shapes: bool) -> Choreography:
        """Without mouth shapes, the jaw bone does the talking."""
        body = self._body(nod)
        return Choreography(
            fps=self._plan.fps,
            hands=_kept_apart({side: self._hand(side, nod) for side in (LEFT, RIGHT)}),
            body=body,
            head_aim=self._head_aim(),
            looked_at=self._looked_at,
            breath=np.sin(2 * np.pi * BREATHS_PER_SECOND * self._time),
            ground=self._ground,
            camera=self._camera,
            face=self._face,
            stride=self._ahead(self._ground.feet[LEFT].place - self._ground.feet[RIGHT].place),
            jaw=np.zeros(len(self._time)) if has_mouth_shapes else self._face.opened,
        )

    def _wander(self, hertz: float, size: float) -> np.ndarray:
        """A slow, never quite repeating drift, so nothing is ever perfectly still."""
        waves = (
            np.sin(2 * np.pi * hertz * f * self._time + self._random.uniform(0, 2 * np.pi))
            for f in (1, 1.73, 2.61)
        )
        return size * sum(waves) / 2

    # --- hands ----------------------------------------------------------------------------

    def _hand_keys(self, side: int) -> list[tuple[float, np.ndarray, bool]]:
        """(time, pose numbers, is this a gesture) in order of time."""
        keys = []
        for relax in self._plan.relaxes:
            name = relax.left if side == LEFT else relax.right
            keys.append((relax.time, HANDS[name].numbers(), name not in ("rest", "clasp")))
        for planned, move in self._moves:
            for key in move.hands:
                name = key.left if side == LEFT else key.right
                if name is None:
                    continue
                use_second = key.on_second and planned.second is not None
                base = planned.second if use_second else planned.time
                pose = sized(HANDS[name], planned.size)
                keys.append((base + key.at, pose, name != "rest"))
        return sorted(keys, key=lambda item: item[0])

    def _hand(self, side: int, nod: np.ndarray) -> np.ndarray:
        fps = self._plan.fps
        keys = self._hand_keys(side)
        which = np.searchsorted([key[0] for key in keys], self._time, "right") - 1
        which = np.maximum(which, 0)
        goal = np.stack([key[1] for key in keys])[which]
        gesturing = ease(np.array([key[2] for key in keys], float)[which], BODY_S, fps)
        hand = ease(goal, HAND_S, fps)
        # The directions are smoothed as real wrist and forearm turns by the arm itself.
        hand[:, FINGERS], hand[:, PALM] = goal[:, FINGERS], goal[:, PALM]
        near_face = hand[:, BY_FACE]
        beat = nod * gesturing * (1 - near_face)
        hand[:, PLACE] += beat[:, None] * [0.012, -0.045, 0.035]
        hand[:, FINGERS.start + 1] -= beat * 0.4
        hand[:, FINGERS.start] += self._wag(side)
        swing = self._opposite_leg(side) * (1 - gesturing)
        hand[:, PLACE.start + 1] += np.abs(swing) * 0.10
        hand[:, PLACE.stop - 1] += swing * 0.55
        for axis, hertz in enumerate((0.19, 0.23, 0.16)):
            hand[:, axis] += self._wander(hertz, 0.007) * (1 - near_face)
        return hand

    def _wag(self, side: int) -> np.ndarray:
        wagging = np.zeros(len(self._time))
        for planned, move in self._moves:
            moves_this_hand = any((k.left if side == LEFT else k.right) for k in move.hands)
            if move.wag and moves_this_hand:
                wagging += move.wag * swell(self._time, planned.time - 0.1, 0.8)
        return wagging * np.sin(2 * np.pi * WAG_HZ * self._time)

    def _opposite_leg(self, side: int) -> np.ndarray:
        """How far the other foot is ahead of the body: arms swing with it."""
        ahead = self._ahead(self._ground.feet[-side].place - self._ground.root)
        return ease(ahead, 0.04, self._plan.fps)

    def _ahead(self, gap: np.ndarray) -> np.ndarray:
        """The part of a distance that lies in the direction the body faces."""
        facing = self._ground.facing
        return np.cos(facing) * gap[:, 2] + np.sin(facing) * gap[:, 0]

    # --- torso and head -------------------------------------------------------------------

    def _body(self, nod: np.ndarray) -> dict[str, np.ndarray]:
        fps, frames = self._plan.fps, len(self._time)
        body = {name: np.zeros(frames) for name in BODY_CHANNELS}
        for planned, move in self._moves:
            for lean in move.body:
                size = swell(self._time, planned.time + lean.at, lean.hold) * planned.size
                for name in BODY_CHANNELS:
                    body[name] += size * getattr(lean, name)
        body = {name: ease(values, BODY_S, fps) for name, values in body.items()}
        body["shake"] *= np.sin(2 * np.pi * SHAKE_HZ * self._time)

        times = [stance.time for stance in self._plan.stances]
        which = np.maximum(np.searchsorted(times, self._time, "right") - 1, 0)
        standing = 1 - 0.7 * self._ground.walking
        for name in STANCE_CHANNELS:
            goal = np.array([getattr(stance, name) for stance in self._plan.stances])[which]
            body[name] += ease(goal, STANCE_S, fps) * standing
        for name, values in bearing_curves(self._plan.moods, self._time, fps).items():
            body[name] += values
        body["forward"] += self._wander(0.09, 0.012) + 0.012 * nod
        body["head_nod"] += self._wander(0.17, 0.012) + 0.055 * nod
        body["head_turn"] += self._wander(0.13, 0.018)
        body["head_tilt"] += self._wander(0.11, 0.012)
        return body

    def _head_aim(self) -> np.ndarray:
        gap = self._looked_at - self._ground.root
        aim = np.arctan2(gap[:, 0], gap[:, 2]) - self._ground.facing
        aim = (aim + np.pi) % (2 * np.pi) - np.pi
        return ease(np.clip(aim, -MOST_HEAD_TURN, MOST_HEAD_TURN), HEAD_AIM_S, self._plan.fps)
