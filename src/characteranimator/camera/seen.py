"""What a camera sees of a face at one moment."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FaceSeen:
    """As the camera sees it: nothing is mirrored, smoothed or made stronger yet."""

    at: float  # time.monotonic() of the picture
    shapes: dict[str, float]  # the ARKit names, such as jawOpen, from 0 to 1
    turn: float  # radians; positive when the person turns to their own left
    nod: float  # radians; positive when they look down
    tilt: float  # radians; positive when the head leans to their own left shoulder
