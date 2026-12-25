"""Arms and legs: reach a point with two bones, within what a real elbow and knee can do."""

import math
from dataclasses import dataclass

import numpy as np

from characteranimator.figure.maths import (
    TINY,
    about,
    angle_of,
    between,
    clamp,
    cross,
    frame,
    length,
    part_of,
    spin_vector,
    unit,
)
from characteranimator.figure.skeleton import SIDES, Skeleton
from characteranimator.performance.footsteps import LEFT, RIGHT

SIDE_NAMES = dict(zip((LEFT, RIGHT), SIDES, strict=True))
NEARLY_STRAIGHT = 0.997
TIGHTEST_BEND = 0.087  # of the whole length: how close the end may come to the start
BENT_AT_REST = 0.007  # of the whole length; less counts as drawn straight
WRIST_LIMIT = 1.05
# A forearm turns about this far either way from its middle position (radians).
FOREARM_MIDDLE, FOREARM_REACH = -0.63, 1.85
WRIST_FOLLOW = 0.10  # share of the way per frame at 60 fps, applied twice


@dataclass(frozen=True)
class Reach:
    upper: np.ndarray  # direction of the first bone
    lower: np.ndarray
    hinge: np.ndarray  # axis the joint bends about


def reach(start: np.ndarray, end: np.ndarray, first: float, second: float, bend_to: np.ndarray):
    """Aim two bones so the second ends at `end`, with the joint pushed towards `bend_to`."""
    gap = end - start
    distance = clamp(
        length(gap),
        abs(first - second) + (first + second) * TIGHTEST_BEND,
        (first + second) * NEARLY_STRAIGHT,
    )
    along = unit(gap)
    reach_along = (first**2 - second**2 + distance**2) / (2 * distance)
    out = math.sqrt(max(first**2 - reach_along**2, 0))
    aside = unit(bend_to - along * bend_to.dot(along))
    joint = start + along * reach_along + aside * out
    return Reach(unit(joint - start), unit(start + along * distance - joint), cross(aside, along))


class TwoBones:
    """The rest shape of an arm or a leg."""

    def __init__(self, start: np.ndarray, joint: np.ndarray, end: np.ndarray, bend_to: np.ndarray):
        self.first = length(joint - start)
        self.second = length(end - joint)
        self.rest_upper = unit(joint - start)
        self.rest_lower = unit(end - joint)
        along = unit(end - start)
        bow = (joint - start) - along * along.dot(joint - start)
        if length(bow) < self.length * BENT_AT_REST:  # drawn straight: bend it the natural way
            bow = bend_to - along * along.dot(bend_to)
        hinge = cross(bow, along)
        self._undo_upper = frame(self.rest_upper, hinge).T
        self._undo_lower = frame(self.rest_lower, hinge).T

    @property
    def length(self) -> float:
        return self.first + self.second

    def turns(self, aim: Reach) -> tuple[np.ndarray, np.ndarray]:
        """Turns from the rest pose for the two bones."""
        return (
            frame(aim.upper, aim.hinge) @ self._undo_upper,
            frame(aim.lower, aim.hinge) @ self._undo_lower,
        )


class Hand:
    """Which way the fingers and the palm face at rest, read from the finger bones if any."""

    def __init__(self, skeleton: Skeleton, side: str, sign: int):
        wrist, elbow = skeleton.at(f"{side}Hand"), skeleton.at(f"{side}LowerArm")
        self.fingers = unit(wrist - elbow)
        hanging = abs(self.fingers[1]) > 0.6
        self.palm = np.array([-sign, 0.0, 0.0]) if hanging else np.array([0.0, -1.0, 0.0])
        if skeleton.has(f"{side}Middle1"):
            self.fingers = unit(skeleton.at(f"{side}Middle1") - wrist)
        if skeleton.has(f"{side}Index1") and skeleton.has(f"{side}Little1"):
            across = skeleton.at(f"{side}Little1") - skeleton.at(f"{side}Index1")
            self.palm = unit(-sign * cross(self.fingers, across))
        self.curl_axis = cross(self.fingers, self.palm)
        self._undo_rest = frame(self.fingers, self.palm).T

    def turn(self, fingers: np.ndarray, palm: np.ndarray) -> np.ndarray:
        return frame(fingers, palm) @ self._undo_rest


class Wrist:
    """Splits a hand's turn into forearm twist and wrist bend, and eases both.

    The twist stays inside what a forearm can do, so the skin never winds up.
    """

    def __init__(self, sign: int, fps: int):
        self._sign = sign
        self._share = 1 - (1 - WRIST_FOLLOW) ** (60 / fps)
        self._smooth: tuple[np.ndarray, np.ndarray] | None = None

    def settle(
        self, wanted: np.ndarray, forearm: np.ndarray, rest_along: np.ndarray, along: np.ndarray
    ) -> tuple[np.ndarray, float]:
        """The hand's turn, and how far the forearm twists for it."""
        hand_along = wanted @ rest_along
        straight = between(hand_along, along) @ wanted
        bend = math.acos(clamp(float(hand_along.dot(along)), -1, 1))
        if bend > WRIST_LIMIT:
            wanted = part_of(wanted @ straight.T, WRIST_LIMIT / bend) @ straight
            straight = between(wanted @ rest_along, along) @ wanted
        twisted = straight @ forearm.T
        twist = self._sign * math.atan2(along.dot(spin_vector(twisted)), twisted.trace() - 1)
        twist = (twist - FOREARM_MIDDLE + math.pi) % (2 * math.pi) - math.pi
        twist = FOREARM_MIDDLE + clamp(twist, -FOREARM_REACH, FOREARM_REACH)
        swing = straight.T @ wanted
        angle = angle_of(swing)
        swing_vector = spin_vector(swing) / (2 * max(math.sin(angle), 1e-6)) * angle
        goal = np.array([twist, *swing_vector])
        first, second = self._smooth or (goal, goal)
        first = first + (goal - first) * self._share
        second = second + (first - second) * self._share
        self._smooth = (first, second)
        eased_twist = float(second[0]) * self._sign
        size = length(second[1:])
        bent = about(second[1:], size) if size > TINY else np.eye(3)
        return about(along, eased_twist) @ forearm @ bent, eased_twist
