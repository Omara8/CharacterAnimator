"""What a camera sees of a person at one moment."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FaceSeen:
    """As the camera sees it: nothing is mirrored, smoothed or made stronger yet."""

    at: float  # time.monotonic() of the picture
    shapes: dict[str, float]  # the ARKit names, such as jawOpen, from 0 to 1
    turn: float  # radians; positive when the person turns to their own left
    nod: float  # radians; positive when they look down
    tilt: float  # radians; positive when the head leans to their own left shoulder


# Where the parts of the body are in `BodySeen.points`. Left and right are the person's own.
LEFT_EAR, RIGHT_EAR = 7, 8
LEFT_SHOULDER, RIGHT_SHOULDER, LEFT_ELBOW, RIGHT_ELBOW = 11, 12, 13, 14
LEFT_WRIST, RIGHT_WRIST = 15, 16
LEFT_HIP, RIGHT_HIP, LEFT_KNEE, RIGHT_KNEE, LEFT_ANKLE, RIGHT_ANKLE = 23, 24, 25, 26, 27, 28


@dataclass(frozen=True)
class BodySeen:
    """As the camera sees it. Points are in metres: x to the right in the picture, y up and z
    towards the camera."""

    at: float  # time.monotonic() of the picture
    points: list[list[float]]  # 33 of them, measured from the middle of the hips
    sure: list[float]  # for each point 0 to 1; 0 outside the picture
    hands: dict[str, list[list[float]]]  # "left" and "right", where seen: 21 points each
