"""Turns the body a camera sees into the character's own: trunk, arms, hands and legs.

Every part follows for as long as the camera sees it. The rest is left to the automatic acting.
"""

from dataclasses import dataclass, field

import numpy as np

from characteranimator.camera import seen as at
from characteranimator.camera.head import matrix_of
from characteranimator.camera.seen import BodySeen
from characteranimator.figure.proportions import MODEL_ARM, MODEL_LEG
from characteranimator.live.spring import Spring
from characteranimator.performance.footsteps import LEFT, RIGHT
from characteranimator.performance.hands import CURL, ELBOW, FINGERS, HANDS, PALM, PLACE, THUMB

SIDES = (LEFT, RIGHT)
SURE, STILL_SURE = 0.5, 0.3  # to begin with a part, and to stay with it
FADE_S = 0.45
PATIENCE_S = 0.5  # a part that is lost for less than this stays as it was
SLOWEST_HZ, QUICKER_HZ = 1.0, 4.0  # a still point is smoothed most; for each m/s more gets through
SPEED_HZ = 1.0
ARM_LENGTHS = (0.8, 2.6)  # of the shoulders' width; anything else is a wrong guess
TRUNK_S, ARM_S, LEG_S = 0.10, 0.07, 0.10
ANOTHER_PLACE = 0.1  # radians; a camera that seems to move this far at once was put elsewhere
USUAL_S = 1.0  # how the trunk is held is measured against the first second
TRUNK = ("forward", "twist", "side", "shrug")
MOST_TWIST = 0.8
TRUNK_LIMITS = np.array([0.6, MOST_TWIST, 0.45, 1.0])
SHRUG_GAIN = 2.5
FULL_CURL, FULL_THUMB = 2.55, 1.65  # what all joints of a finger bend together at a curl of 1
RELAXED_BEND = 0.25  # radians that the joints of a flat hand seem to bend
FARTHEST_STEP, LEAST_LIFT, DEEPEST_SINK = 0.45, 0.04, 0.45  # metres on the designed body
ELBOW_REST = np.array(HANDS["rest"].numbers()[ELBOW])
PALM_REST = np.array(HANDS["rest"].numbers()[PALM])
ELBOW_REST_SHARE = 0.05  # metres; decides for an arm that is nearly straight


@dataclass(frozen=True)
class Posture:
    """Shares are how far the camera has taken over a part, 0 to 1."""

    trunk_share: float = 0.0
    trunk: dict[str, float] = field(default_factory=lambda: dict.fromkeys(TRUNK, 0.0))
    arm_shares: dict[int, float] = field(default_factory=lambda: dict.fromkeys(SIDES, 0.0))
    arms: dict[int, np.ndarray] = field(default_factory=dict)  # as `HandPose.numbers`
    leg_share: float = 0.0
    sink: float = 0.0
    sideways: float = 0.0  # of the hips over the feet
    steps: dict[int, np.ndarray] = field(default_factory=dict)  # how far each foot is moved


NOBODY = Posture()


class Steady:
    """Takes the trembling out of points that hardly move, and lets quick movements through."""

    def __init__(self):
        self._at = 0.0
        self._points: np.ndarray | None = None
        self._speeds: np.ndarray | None = None

    def step(self, at_time: float, points: np.ndarray) -> np.ndarray:
        seconds = at_time - self._at
        if self._points is None or seconds > PATIENCE_S:
            self._at, self._points, self._speeds = at_time, points, np.zeros_like(points)
        elif seconds > 0:
            speeds = (points - self._points) / seconds
            self._speeds = self._speeds + (speeds - self._speeds) * _share(SPEED_HZ, seconds)
            quick = np.linalg.norm(self._speeds, axis=1, keepdims=True)
            share = _share(SLOWEST_HZ + QUICKER_HZ * quick, seconds)
            self._at, self._points = at_time, self._points + (points - self._points) * share
        return self._points


def _share(hertz: float | np.ndarray, seconds: float) -> float | np.ndarray:
    """How far a value goes towards a new one within this time."""
    return 1 - np.exp(-2 * np.pi * hertz * seconds)


class Part:
    """Fades in while it is seen well, and out in its last pose."""

    def __init__(self, seconds: float, fps: int):
        self._seconds, self._fps = seconds, fps
        self._fade, self._is_followed = 0.0, False
        self._goal: np.ndarray | None = None
        self._missing_s = 0.0
        self._spring: Spring | None = None
        self.pose: np.ndarray | None = None

    @property
    def share(self) -> float:
        return self._fade**2 * (3 - 2 * self._fade)

    def step(self, goal: np.ndarray | None, sure: float) -> None:
        if goal is not None and sure > (STILL_SURE if self._is_followed else SURE):
            self._is_followed, self._goal, self._missing_s = True, goal, 0.0
        else:
            self._missing_s += 1 / self._fps
            self._is_followed = self._is_followed and self._missing_s < PATIENCE_S
        change = (1 if self._is_followed else -1) / (FADE_S * self._fps)
        if self._is_followed:
            if self._spring is None or self._fade == 0:
                self._spring = Spring(self._seconds, self._fps, self._goal, stages=1)
            self.pose = self._spring.step(self._goal).copy()
        self._fade = min(max(self._fade + change, 0.0), 1.0)


class Usual:
    """Gives numbers as differences from what they were at first."""

    def __init__(self, samples: int):
        self._samples = samples
        self._sum, self._count = 0.0, 0

    def beyond(self, now: np.ndarray) -> np.ndarray | None:
        """None until enough was seen."""
        if self._count < self._samples:
            self._sum, self._count = self._sum + now, self._count + 1
            return None
        return now - self._sum / self._count

    @property
    def mean(self) -> np.ndarray:
        return self._sum / self._count


class CameraBody:
    """Call `step` once per frame."""

    def __init__(self, fps: int, shoulder: float):
        """`shoulder` is how far a shoulder is from the middle, on the designed body."""
        self._fps, self._shoulder = fps, shoulder
        self._trunk = Part(TRUNK_S, fps)
        self._arms = {side: Part(ARM_S, fps) for side in SIDES}
        self._legs = Part(LEG_S, fps)
        self._hands = {side: HANDS["rest"].numbers() for side in SIDES}
        self._steady = Steady()
        self._straight: np.ndarray | None = None  # as it was last
        self._measured_from: np.ndarray | None = None  # as it was when the usual was found out
        self._from_shoulders: np.ndarray | None = None
        self.forget_stance()

    def forget_stance(self) -> None:
        """How the person usually stands before the camera has to be found out again."""
        self._from_shoulders = None
        self._find_usual()

    def _find_usual(self) -> None:
        samples = round(USUAL_S * self._fps)
        self._upper, self._lean, self._stance = (Usual(samples) for _ in range(3))

    def step(
        self,
        seen: BodySeen | None,
        straight: np.ndarray | None,
        *,
        mirror: bool,
        as_filmed: bool = False,
        has_limbs: bool = True,
    ) -> Posture:
        """`straight` is how the camera sees a head that looks straight ahead: turn, nod, tilt.
        Without a face, as from far away, the shoulders have to tell it. `as_filmed` keeps the chest
        turned away from the head as it is, for a character seen from the same place. Without
        `has_limbs` only the trunk is followed, and arms and legs act by themselves."""
        if straight is None and seen is not None:
            straight = self._straight_by_shoulders(seen)
        if straight is None or seen is None:
            self._let_go()
            return self._posture(mirror)
        self._notice_another_place(straight)
        view = matrix_of(*self._measured_from).T
        points = self._steady.step(seen.at, np.array(seen.points)) @ view.T
        sure = np.array(seen.sure)
        chest = chest_of(points)
        trunk = self._trunk_goal(points, sure)
        if trunk is not None and as_filmed:
            x, _, z = matrix_of(*straight).T @ view.T @ chest[:, 2]
            trunk[1] = np.clip(np.arctan2(x, z), -MOST_TWIST, MOST_TWIST)
        self._trunk.step(trunk, min(sure[at.LEFT_SHOULDER], sure[at.RIGHT_SHOULDER]))
        if not has_limbs:
            self._let_go_of_limbs()
            return self._posture(mirror)
        for side in SIDES:
            self._follow_arm(side, points @ chest, sure, seen, view.T @ chest)
        legs = [at.LEFT_HIP, at.RIGHT_HIP, at.LEFT_KNEE, at.RIGHT_KNEE]
        legs += [at.LEFT_ANKLE, at.RIGHT_ANKLE]
        leg_sure = float(sure[legs].min())
        self._legs.step(self._leg_goal(points) if leg_sure > STILL_SURE else None, leg_sure)
        return self._posture(mirror)

    def _notice_another_place(self, straight: np.ndarray) -> None:
        """What comes round slowly does not change how the person usually stands."""
        if self._straight is None or np.abs(straight - self._straight).max() > ANOTHER_PLACE:
            self._measured_from = straight
            self._find_usual()
        self._straight = straight

    def _straight_by_shoulders(self, seen: BodySeen) -> np.ndarray | None:
        """As they were when the camera saw them first."""
        if self._from_shoulders is None:
            if min(seen.sure[at.LEFT_SHOULDER], seen.sure[at.RIGHT_SHOULDER]) < SURE:
                return None
            left, right = np.array([seen.points[at.LEFT_SHOULDER], seen.points[at.RIGHT_SHOULDER]])
            across = left - right
            self._from_shoulders = np.array([np.arctan2(-across[2], across[0]), 0.0, 0.0])
        return self._from_shoulders

    def _let_go(self) -> None:
        self._trunk.step(None, 0.0)
        self._let_go_of_limbs()

    def _let_go_of_limbs(self) -> None:
        for part in (self._legs, *self._arms.values()):
            part.step(None, 0.0)

    def _trunk_goal(self, points: np.ndarray, sure: np.ndarray) -> np.ndarray | None:
        """In the order of TRUNK, as differences from the usual."""
        shoulders = (points[at.LEFT_SHOULDER] + points[at.RIGHT_SHOULDER]) / 2
        across = points[at.LEFT_SHOULDER] - points[at.RIGHT_SHOULDER]
        ears = (points[at.LEFT_EAR] + points[at.RIGHT_EAR]) / 2
        level = np.hypot(across[0], across[2])
        raised = (shoulders[1] - ears[1]) / max(np.linalg.norm(across), 0.1)
        upper = self._upper.beyond(
            np.array(
                [np.arctan2(-across[2], across[0]), np.arctan2(across[1], level), raised], float
            )
        )
        if upper is None:
            return None
        lean = 0.0
        if min(sure[at.LEFT_HIP], sure[at.RIGHT_HIP]) > SURE:
            hips = (points[at.LEFT_HIP] + points[at.RIGHT_HIP]) / 2
            _, up, ahead = shoulders - hips
            further = self._lean.beyond(np.array([np.arctan2(ahead, up)]))
            lean = 0.0 if further is None else float(further[0])
        goal = np.array([lean, upper[0], upper[1], upper[2] * SHRUG_GAIN])
        return np.clip(goal, -TRUNK_LIMITS, TRUNK_LIMITS)

    def _follow_arm(
        self,
        side: int,
        points: np.ndarray,
        sure: np.ndarray,
        seen: BodySeen,
        to_chest: np.ndarray,
    ) -> None:
        """`points` are seen from the chest, and `to_chest` turns those of a hand the same way."""
        is_left = side == LEFT
        shoulder, elbow, wrist = (
            points[left if is_left else right]
            for left, right in (
                (at.LEFT_SHOULDER, at.RIGHT_SHOULDER),
                (at.LEFT_ELBOW, at.RIGHT_ELBOW),
                (at.LEFT_WRIST, at.RIGHT_WRIST),
            )
        )
        outward = np.array([side, 1, 1])
        arm = np.linalg.norm(elbow - shoulder) + np.linalg.norm(wrist - elbow)
        hand = self._hands[side].copy()
        place = (wrist - shoulder) * outward * MODEL_ARM / max(arm, 0.1)
        hand[PLACE] = place + [self._shoulder, 0, 0]
        aside = (elbow - (shoulder + wrist) / 2) * outward
        hand[ELBOW] = _unit(aside + ELBOW_REST * ELBOW_REST_SHARE)
        shape = seen.hands.get("left" if is_left else "right")
        if shape:
            joints = np.array(shape) @ to_chest
            fingers, palm = hand_ways(joints[9] - joints[0], joints[5], joints[17], joints[0], side)
            hand[CURL], hand[THUMB] = curls(joints)
        else:
            fingers = _unit(wrist - elbow)
            palm = _unit(PALM_REST * outward - fingers * (PALM_REST * outward @ fingers))
        hand[FINGERS], hand[PALM] = fingers * outward, palm * outward
        self._hands[side] = hand
        places = (
            (at.LEFT_SHOULDER, at.LEFT_WRIST) if is_left else (at.RIGHT_SHOULDER, at.RIGHT_WRIST)
        )
        width = np.linalg.norm(points[at.LEFT_SHOULDER] - points[at.RIGHT_SHOULDER])
        is_likely = ARM_LENGTHS[0] < arm / max(width, 0.1) < ARM_LENGTHS[1]
        self._arms[side].step(hand if is_likely else None, float(sure[list(places)].min()))

    def _leg_goal(self, points: np.ndarray) -> np.ndarray | None:
        """How far the hips sink and go sideways, then the way of the left and the right foot."""
        hips = (points[at.LEFT_HIP] + points[at.RIGHT_HIP]) / 2
        feet = points[[at.LEFT_ANKLE, at.RIGHT_ANKLE]] - hips
        now = np.array([-feet[:, 1].min(), *feet[0, [0, 2]], *feet[1, [0, 2]]])
        moved = self._stance.beyond(now)
        if moved is None:
            return None
        scale = MODEL_LEG / max(self._stance.mean[0], 0.3)
        lifts = np.maximum((feet[:, 1] - feet[:, 1].min()) * scale - LEAST_LIFT, 0)
        level = np.clip(moved[1:] * scale, -FARTHEST_STEP, FARTHEST_STEP)
        sink = np.clip(-moved[0] * scale, 0, DEEPEST_SINK)
        both = shared(level[0], level[2])
        left, right = (level[0] - both, lifts[0], level[1]), (level[2] - both, lifts[1], level[3])
        return np.array([sink, -both, *left, *right])

    def _posture(self, mirror: bool) -> Posture:
        """A mirror image swaps the sides."""
        way = -1 if mirror else 1
        trunk = self._trunk.pose if self._trunk.pose is not None else np.zeros(len(TRUNK))
        trunk = trunk * [1, way, way, 1]
        legs = self._legs.pose if self._legs.pose is not None else np.zeros(8)
        steps = {LEFT: legs[2:5], RIGHT: legs[5:8]}
        return Posture(
            trunk_share=self._trunk.share,
            trunk=dict(zip(TRUNK, trunk.tolist(), strict=True)),
            arm_shares={side: self._arms[side * way].share for side in SIDES},
            arms={side: self._hands_now(side * way) for side in SIDES},
            leg_share=self._legs.share,
            sink=float(legs[0]),
            sideways=float(legs[1]) * way,
            steps={side: steps[side * way] * [way, 1, 1] for side in SIDES},
        )

    def _hands_now(self, side: int) -> np.ndarray:
        pose = self._arms[side].pose
        return self._hands[side] if pose is None else pose


def chest_of(points: np.ndarray) -> np.ndarray:
    """Which way the chest faces: its left, up and ahead as columns."""
    across = _unit(points[at.LEFT_SHOULDER] - points[at.RIGHT_SHOULDER])
    ahead = _unit(np.cross(across, [0.0, 1.0, 0.0]))
    return np.stack([across, np.cross(ahead, across), ahead], axis=1)


def shared(left: float, right: float) -> float:
    """What both feet move the same way, which are then the hips that moved the other way."""
    if left * right <= 0:
        return 0.0
    return min(left, right, key=abs)


def hand_ways(
    ahead: np.ndarray, index: np.ndarray, little: np.ndarray, wrist: np.ndarray, side: int
) -> tuple[np.ndarray, np.ndarray]:
    """Which way the fingers point and the palm faces."""
    palm = -side * np.cross(index - wrist, little - wrist)
    return _unit(ahead), _unit(palm)


def curls(joints: np.ndarray) -> tuple[np.ndarray, float]:
    """How far the four fingers and the thumb are bent, from the 21 points of a hand."""
    fingers = [_bend(joints[[0, *range(first, first + 4)]]) for first in (5, 9, 13, 17)]
    thumb = _bend(joints[1:5]) / FULL_THUMB
    bent = np.maximum(np.array(fingers) - RELAXED_BEND, 0) / FULL_CURL
    return np.minimum(bent, 1.5), min(thumb, 1.2)


def _bend(chain: np.ndarray) -> float:
    """All angles between the pieces of a chain together, radians."""
    ways = np.array([_unit(piece) for piece in np.diff(chain, axis=0)])
    return float(np.arccos(np.clip((ways[1:] * ways[:-1]).sum(axis=1), -1, 1)).sum())


def _unit(way: np.ndarray) -> np.ndarray:
    return way / max(np.linalg.norm(way), 1e-6)
