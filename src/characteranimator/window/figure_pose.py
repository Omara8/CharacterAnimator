"""Bends a simple figure into the pose a move asks for. Metres, from the middle of its shoulders.

`x` points to the figure's left, `y` up and `z` towards the viewer. The sizes and the way the arms
are solved are those of the real character, so a picture never shows an arm that cannot be.
"""

from dataclasses import dataclass

import numpy as np

from characteranimator.figure.maths import angle_of, between, euler, frame, part_of, unit
from characteranimator.performance import hands
from characteranimator.performance.arms import FINGER_SHARES, SHRUG_LIFT, THUMB_SHARES
from characteranimator.performance.limbs import WRIST_LIMIT, reach

LEFT, RIGHT = 1, -1
UPPER_ARM, FOREARM = 0.296, 0.279
COLLAR = np.array([0.04, 0.01, 0.0])  # where the collar bone starts, on the left
SHOULDER = np.array([0.15, -0.01, 0.0])  # from there to the arm
BACK_BENDS_AT = np.array([0.0, -0.3, 0.0])
WAIST = np.array([0.12, -0.8, 0.0])  # below the edge of every picture
NECK, HEAD = np.array([0.0, 0.03, 0.0]), np.array([0.0, 0.15, 0.02])
SKULL = np.array([0.0, 0.075, 0.03])  # the middle of the head, from the head bone
EYES = np.array([0.0, 0.066, 0.112])
EYE_GAP = 0.034
MOUTH = np.array([[0.022, -0.066, -0.012], [0.0, -0.082, 0.0], [-0.022, -0.066, -0.012]])
HAND_SIZE = 1.2  # a little larger than life, to be seen in a small picture
KNUCKLES = 0.085 * HAND_SIZE
FINGER_SPREAD = tuple(0.021 * HAND_SIZE * step for step in (1.5, 0.5, -0.5, -1.5))
FINGER_BONES = tuple(HAND_SIZE * length for length in (0.040, 0.026, 0.020))
THUMB_BONES = tuple(HAND_SIZE * length for length in (0.034, 0.030, 0.022))


@dataclass(frozen=True)
class ArmPose:
    shoulder: np.ndarray
    elbow: np.ndarray
    wrist: np.ndarray
    knuckles: np.ndarray  # the first and the last one
    fingers: tuple[np.ndarray, ...]  # the joints of each finger, the thumb first


@dataclass(frozen=True)
class FigurePose:
    waist: np.ndarray  # its left and its right end
    neck: np.ndarray
    skull: np.ndarray
    head: np.ndarray  # how the head is turned
    eyes: np.ndarray  # the left and the right one
    mouth: np.ndarray  # its corners, and the bend between them
    arms: dict[int, ArmPose]


@dataclass(frozen=True)
class _Frame:
    """What the arms hang from, and what their hands are measured from."""

    middle: np.ndarray  # between the shoulders
    chest: np.ndarray
    head: np.ndarray
    eyes: np.ndarray


def pose_figure(held: dict[int, np.ndarray], body: dict[str, float]) -> FigurePose:
    """`held` is `HandPose.numbers()` for each side, `body` an amount for each body channel."""
    side = body["side"] + body["hip"] * 1.35
    chest = euler(body["forward"], body["twist"], side)
    down = np.array([0.0, -body["sink"], 0.0])
    middle = BACK_BENDS_AT - chest @ BACK_BENDS_AT + down
    head = chest @ euler(
        body["head_nod"] - body["forward"] * 0.6,
        body["head_turn"] + body["shake"] - body["twist"] * 0.6,
        body["head_tilt"] - side * 0.5,
    )
    bone = middle + chest @ HEAD
    stands = _Frame(middle, chest, head, bone + head @ EYES)
    return FigurePose(
        waist=np.array([WAIST * [end, 1, 1] + down for end in (LEFT, RIGHT)]),
        neck=middle + chest @ NECK,
        skull=bone + head @ SKULL,
        head=head,
        eyes=np.array([stands.eyes + head @ [end * EYE_GAP, 0, 0] for end in (LEFT, RIGHT)]),
        mouth=stands.eyes + MOUTH @ head.T,
        arms={end: _arm(end, hand, body["shrug"], stands) for end, hand in held.items()},
    )


def _arm(side: int, hand: np.ndarray, shrug: float, stands: _Frame) -> ArmPose:
    outward = np.array([side, 1, 1])
    lift = np.clip(hand[hands.PLACE][1] + 0.30, 0, 0.5) * 0.30 + shrug * SHRUG_LIFT
    collar = euler(0, 0, side * lift)
    shoulder = stands.middle + stands.chest @ (COLLAR * outward + collar @ (SHOULDER * outward))
    near_face = float(np.clip(hand[hands.BY_FACE], 0, 1))
    goal = stands.middle + (stands.eyes - stands.middle) * near_face
    goal = goal + stands.chest @ (hand[hands.PLACE] * outward)
    elbow_way, fingers, palm = (
        stands.chest @ (hand[part] * outward) for part in (hands.ELBOW, hands.FINGERS, hands.PALM)
    )
    aim = reach(shoulder, goal, UPPER_ARM, FOREARM, elbow_way)
    elbow = shoulder + aim.upper * UPPER_ARM
    wrist = elbow + aim.lower * FOREARM
    turn = _within_wrist(frame(fingers, palm), aim.lower)
    knuckles = np.array([_knuckle(wrist, turn, side, FINGER_SPREAD[end]) for end in (0, -1)])
    return ArmPose(shoulder, elbow, wrist, knuckles, _fingers(wrist, turn, side, hand))


def _within_wrist(turn: np.ndarray, forearm: np.ndarray) -> np.ndarray:
    """A wrist bends only so far: beyond that the hand follows the forearm."""
    straight = between(turn[:, 0], forearm) @ turn
    bend = turn @ straight.T
    angle = angle_of(bend)
    return turn if angle <= WRIST_LIMIT else part_of(bend, WRIST_LIMIT / angle) @ straight


def _knuckle(wrist: np.ndarray, turn: np.ndarray, side: int, aside: float) -> np.ndarray:
    along, _palm, across = turn.T
    return wrist + along * KNUCKLES - across * side * aside


def _fingers(
    wrist: np.ndarray, turn: np.ndarray, side: int, hand: np.ndarray
) -> tuple[np.ndarray, ...]:
    along, palm, across = turn.T
    to_thumb = -side * across
    thumb = _bent(
        wrist + along * 0.02 + to_thumb * 0.025,
        unit(along * 0.6 + to_thumb * 0.75),
        unit(palm * 0.6 - to_thumb * 0.8),
        hand[hands.THUMB] * np.array(THUMB_SHARES),
        THUMB_BONES,
    )
    others = (
        _bent(
            _knuckle(wrist, turn, side, aside),
            unit(along + to_thumb * aside * 1.5),
            palm,
            curl * np.array(FINGER_SHARES),
            FINGER_BONES,
        )
        for aside, curl in zip(FINGER_SPREAD, hand[hands.CURL], strict=True)
    )
    return (thumb, *others)


def _bent(
    start: np.ndarray,
    along: np.ndarray,
    inward: np.ndarray,
    bends: np.ndarray,
    lengths: tuple[float, ...],
) -> np.ndarray:
    """The joints of a finger whose bones each bend a little further inward."""
    joints = [start]
    for angle, length in zip(np.cumsum(bends), lengths, strict=True):
        way = unit(np.cos(angle) * along + np.sin(angle) * inward)
        joints.append(joints[-1] + way * length)
    return np.array(joints)
