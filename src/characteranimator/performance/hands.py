"""Every named hand position. They are kept in `hand_poses`, by where they are used."""

from characteranimator.performance.hand_pose import (
    BY_FACE,
    CURL,
    ELBOW,
    FINGERS,
    PALM,
    PLACE,
    THUMB,
    HandPose,
)
from characteranimator.performance.hand_poses.acting import ACTING
from characteranimator.performance.hand_poses.at_the_face import AT_THE_FACE
from characteranimator.performance.hand_poses.in_front import IN_FRONT
from characteranimator.performance.hand_poses.signs import SIGNS
from characteranimator.performance.hand_poses.standing import STANDING

__all__ = [
    "BY_FACE",
    "CURL",
    "ELBOW",
    "FINGERS",
    "HANDS",
    "PALM",
    "PLACE",
    "THUMB",
    "HandPose",
]

HANDS: dict[str, HandPose] = {**IN_FRONT, **AT_THE_FACE, **STANDING, **SIGNS, **ACTING}
