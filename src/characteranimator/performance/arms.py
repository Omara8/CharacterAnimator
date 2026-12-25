"""Puts one arm and its hand where the choreography wants them."""

import math

import numpy as np

from characteranimator.figure.maths import (
    Hinges,
    about,
    between,
    clamp,
    cross,
    euler,
    length,
    part_of,
    unit,
)
from characteranimator.figure.proportions import Proportions
from characteranimator.figure.skeleton import FINGERS, TORSO, Skeleton
from characteranimator.performance import hands
from characteranimator.performance.choreography import Choreography
from characteranimator.performance.limbs import SIDE_NAMES, Hand, TwoBones, Wrist, reach
from characteranimator.performance.posed import Posed

BACKWARD = np.array([0.0, 0.0, -1.0])
FINGER_SHARES = (0.8, 1.05, 0.7)
THUMB_SHARES = (0.35, 0.6, 0.7)
SHRUG_LIFT = 0.42
WRIST_THICKNESS_M = 0.02
BELOW_SHOULDERS_M = 0.1  # the body counts in full from here down
# How much of the elbow's spin each half of the upper arm's skin follows, as muscle does.
UPPER_SPIN, UPPER_SPIN_ALONE, LOWER_HALF_SPIN = 0.25, 0.6, 0.7


def _thumb_axis(bones: Skeleton, hand: Hand, name: str) -> np.ndarray | None:
    """The thumb folds across the palm, towards the little finger."""
    tip = next((n for n in (f"{name}Thumb3", f"{name}Thumb2") if bones.has(n)), None)
    if tip is None or not bones.has(f"{name}Thumb1"):
        return None
    across = hand.palm + hand.fingers * 0.3
    if bones.has(f"{name}Little1") and bones.has(f"{name}Index1"):
        across = across + unit(bones.at(f"{name}Little1") - bones.at(f"{name}Index1")) * 1.8
    return cross(bones.at(tip) - bones.at(f"{name}Thumb1"), across)


class Fingers:
    """Curls the fingers and the thumb of one hand, as far as the rig has them."""

    def __init__(self, skeleton: Skeleton, hand: Hand, side: int, fps: int):
        self._side, self._fps, name = side, fps, SIDE_NAMES[side]
        axes = dict.fromkeys(FINGERS, hand.curl_axis)
        shares = dict.fromkeys(FINGERS, FINGER_SHARES)
        thumb_axis = _thumb_axis(skeleton, hand, name)
        if thumb_axis is not None:
            axes["Thumb"], shares["Thumb"] = thumb_axis, THUMB_SHARES
        self._hinges = Hinges(np.array(list(axes.values())))
        self._shares = np.array(list(shares.values())).T  # a row per joint, a column per finger
        self._joints = [self._bones_at(skeleton, name, joint, list(axes)) for joint in (1, 2, 3)]

    @staticmethod
    def _bones_at(
        skeleton: Skeleton, name: str, joint: int, fingers: list[str]
    ) -> tuple[np.ndarray, np.ndarray]:
        """The bones at one joint of the fingers, and the column of the finger each is in."""
        titles = [f"{name}{finger}{joint}" for finger in fingers]
        columns = [column for column, title in enumerate(titles) if skeleton.has(title)]
        bones = [skeleton.index[titles[column]] for column in columns]
        return np.array(bones, int), np.array(columns, int)

    def pose(self, posed: Posed, i: int, hand: np.ndarray) -> None:
        stir = 0.03 * np.sin(i / self._fps * 1.3 + self._side + np.arange(len(FINGERS)))
        fingers = np.minimum(np.maximum(hand[hands.CURL] + stir, -0.1), 1.6)
        curls = np.append(fingers, hand[hands.THUMB])[: self._shares.shape[1]]
        turns = self._hinges.turns(self._shares * curls)
        for (bones, columns), turn in zip(self._joints, turns, strict=True):
            posed.hang_bones(bones, turn[columns])


class Arm:
    """`side` is +1 for the left arm and -1 for the right."""

    def __init__(
        self, skeleton: Skeleton, proportions: Proportions, moves: Choreography, side: int
    ):
        self._moves, self._size, self._side = moves, proportions, side
        self._name = name = SIDE_NAMES[side]
        self._arm = TwoBones(
            *(skeleton.at(f"{name}{bone}") for bone in ("UpperArm", "LowerArm", "Hand")), BACKWARD
        )
        self._hand = Hand(skeleton, name, side)
        self._wrist = Wrist(side, moves.fps)
        self._chest = next(bone for bone in reversed(TORSO) if skeleton.has(bone))
        shoulders = (skeleton.at("LeftUpperArm") + skeleton.at("RightUpperArm")) / 2
        self._shoulders = shoulders - skeleton.at(self._chest)
        self._chest_front = proportions.torso_front + skeleton.at("Spine")[2] - shoulders[2]
        self._fingers = Fingers(skeleton, self._hand, side, moves.fps)
        self._outward = np.array([side, 1, 1])
        self._spin_share = UPPER_SPIN if skeleton.has(f"{name}UpperArmTwist") else UPPER_SPIN_ALONE
        self._to_twist = {
            bone: length(skeleton.at(f"{name}{bone}Twist") - skeleton.at(f"{name}{bone}"))
            for bone in ("UpperArm", "LowerArm")
            if skeleton.has(f"{name}{bone}Twist")
        }

    def pose(self, posed: Posed, i: int) -> None:
        name, arm, hand = self._name, self._arm, self._moves.hands[self._side][i]
        chest_turn = posed.way(self._chest)
        self._raise_shoulder(posed, i, hand)
        posed.hang(f"{name}UpperArm")
        shoulder = posed.spot(f"{name}UpperArm")
        elbow_way = chest_turn @ (hand[hands.ELBOW] * self._outward)
        aim = reach(shoulder, self._goal(posed, hand), arm.first, arm.second, elbow_way)
        upper, lower = arm.turns(aim)
        elbow = shoulder + aim.upper * arm.first
        fingers, palm = (
            chest_turn @ (hand[part] * self._outward) for part in (hands.FINGERS, hands.PALM)
        )
        hand_turn, twist = self._wrist.settle(
            self._hand.turn(fingers, palm), lower, arm.rest_lower, aim.lower
        )
        hanging = between(chest_turn @ arm.rest_upper, aim.upper) @ chest_turn
        spin = upper @ hanging.T
        posed.set(f"{name}UpperArm", shoulder, part_of(spin, self._spin_share) @ hanging)
        posed.set(f"{name}LowerArm", elbow, lower)
        self._half_way(posed, "UpperArm", aim.upper, part_of(spin, LOWER_HALF_SPIN) @ hanging)
        self._half_way(posed, "LowerArm", aim.lower, about(aim.lower, twist * 0.5) @ lower)
        posed.set(f"{name}Hand", elbow + aim.lower * arm.second, hand_turn)
        self._fingers.pose(posed, i, hand)

    def _raise_shoulder(self, posed: Posed, i: int, hand: np.ndarray) -> None:
        """The collar bone follows a hand that goes high or far forward."""
        _, height, ahead = hand[hands.PLACE].tolist()
        lift = clamp(height + 0.30, 0, 0.5) * 0.30 + self._moves.body["shrug"][i] * SHRUG_LIFT
        forward = clamp(ahead - 0.1, 0, 0.4) * 0.25
        turn = euler(0, -self._side * forward, self._side * lift)
        posed.hang(f"{self._name}Shoulder", turn)

    def _goal(self, posed: Posed, hand: np.ndarray) -> np.ndarray:
        """Hand places are measured from the shoulders, or from the eyes for moves at the face."""
        near_face = clamp(float(hand[hands.BY_FACE]), 0, 1)
        chest, head = posed.way(self._chest), posed.way("Head")
        by_chest = posed.spot(self._chest) + chest @ self._shoulders
        by_face = posed.spot("Head") + head @ self._size.eyes
        scale = self._size.arm + (self._size.head - self._size.arm) * near_face
        x, y, z = (hand[hands.PLACE] * scale).tolist()
        clear_x, clear_z = self._outside_body(x, y, z)
        x, z = x + (clear_x - x) * (1 - near_face), z + (clear_z - z) * (1 - near_face)
        origin = by_chest + (by_face - by_chest) * near_face
        return origin + chest @ np.array([x * self._side, y, z])

    def _outside_body(self, x: float, y: float, z: float) -> tuple[float, float]:
        """Move a hand below the shoulders out of an oval around the body."""
        wide = self._size.torso_width + WRIST_THICKNESS_M
        deep = self._chest_front + WRIST_THICKNESS_M
        inside = math.hypot(x / wide, z / deep)
        if inside >= 1 or y >= 0:
            return x, z
        grow = 1 + (1 / max(inside, 0.3) - 1) * min(-y / BELOW_SHOULDERS_M, 1.0)
        return x * grow, z * grow

    def _half_way(self, posed: Posed, bone: str, way: np.ndarray, turn: np.ndarray) -> None:
        """A twist bone sits part of the way down the bone it belongs to."""
        if bone in self._to_twist:
            place = posed.spot(f"{self._name}{bone}") + way * self._to_twist[bone]
            posed.set(f"{self._name}{bone}Twist", place, turn)
