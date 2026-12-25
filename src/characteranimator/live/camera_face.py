"""Turns the face a camera sees into the character's own: head, eyes, lids, brows and mouth.

Angles follow the channels of the body: a turn above 0 goes to the character's own left, a nod
above 0 goes down, and a tilt above 0 leans to the character's own right shoulder.
"""

from dataclasses import dataclass, field

import numpy as np

from characteranimator.camera.seen import FaceSeen
from characteranimator.live.spring import Spring
from characteranimator.performance.face import both_sides

FADE_S = 0.4
HEAD_S, SHAPES_S, EYES_S = 0.09, 0.06, 0.035
FINDING_STRAIGHT_S = 1.0  # the head's usual direction is the middle of what is seen this long
FORGET_AFTER_S = 3.0  # a face that was gone for longer is a new one
MOUTH_OPENS_S, MOUTH_YIELDS_S = 0.3, 0.05  # to the camera when the voice stops, and back to it

# As the camera sees them, shape -> (amount on a relaxed face, amount at which it is full).
RANGES = {
    "browInnerUp": (0.10, 0.80),
    "browDown*": (0.05, 0.60),
    "browOuterUp*": (0.10, 0.75),
    "eyeBlink*": (0.15, 0.55),
    "eyeSquint*": (0.40, 0.85),
    "eyeWide*": (0.05, 0.45),
    "cheekPuff": (0.10, 0.60),
    "cheekSquint*": (0.05, 0.50),
    "noseSneer*": (0.05, 0.50),
    "mouthSmile*": (0.05, 0.75),
    "mouthFrown*": (0.05, 0.50),
    "mouthPucker": (0.25, 0.90),
    "mouthFunnel": (0.10, 0.60),
    "mouthLeft": (0.05, 0.50),
    "mouthRight": (0.05, 0.50),
    "mouthPress*": (0.15, 0.60),
    "mouthStretch*": (0.10, 0.60),
    "mouthDimple*": (0.10, 0.60),
    "mouthRollLower": (0.15, 0.70),
    "mouthRollUpper": (0.15, 0.70),
    "mouthShrugLower": (0.20, 0.70),
    "mouthShrugUpper": (0.20, 0.70),
    "mouthLowerDown*": (0.10, 0.60),
    "mouthUpperUp*": (0.10, 0.60),
    "jawOpen": (0.04, 0.60),
    "jawLeft": (0.05, 0.50),
    "jawRight": (0.05, 0.50),
}
MOST_RELAXED = 0.65  # of the full amount: a shape can always still be seen to move
WITH_THE_VOICE = ("mouthSmile", "mouthFrown")  # the other mouth shapes wait until it is quiet
BLINKS = both_sides("eyeBlink*")
EYE_SHAPES = tuple(
    one for way in ("Out", "In", "Down", "Up") for one in both_sides(f"eyeLook{way}*")
)
EYE_REACH = np.array([0.5, 0.4])  # radians to the side and up or down at a full eyeLook shape
HEAD_LIMITS = np.array([0.70, 0.45, 0.38])  # turn, nod, tilt
GAZE_LIMITS = np.array([0.9, 0.6])

SHAPES = tuple(one for name in RANGES for one in both_sides(name))


def other_side(name: str) -> str:
    for side, other in (("Left", "Right"), ("Right", "Left")):
        if name.endswith(side):
            return name.removesuffix(side) + other
    return name


RELAXED, FULL = (
    np.array([amounts[end] for name, amounts in RANGES.items() for _ in both_sides(name)])
    for end in (0, 1)
)
SWAPPED = np.array([SHAPES.index(other_side(name)) for name in SHAPES])
IS_BLINK = np.array([name in BLINKS for name in SHAPES])
IS_MOUTH = np.array([name.startswith(("mouth", "jaw")) for name in SHAPES])
IS_WITH_THE_VOICE = np.array([name.startswith(WITH_THE_VOICE) for name in SHAPES])
FACE_NAMES = tuple(name for name in SHAPES if name not in BLINKS)


@dataclass(frozen=True)
class Followed:
    """`share` is how far the camera has taken over. All other numbers already contain it."""

    share: float = 0.0
    shapes: dict[str, float] = field(default_factory=dict)  # FACE_NAMES and EYE_SHAPES
    blinks: dict[str, float] = field(default_factory=lambda: dict.fromkeys(BLINKS, 0.0))
    turn: float = 0.0
    nod: float = 0.0
    tilt: float = 0.0
    gaze: np.ndarray = field(default_factory=lambda: np.zeros(2))  # away from the camera, radians
    opened: float = 0.0


NOBODY = Followed()


class CameraFace:
    """Call `step` once per frame. A face that is gone fades out in its last pose."""

    def __init__(self, fps: int):
        self._fps = fps
        self._signs, self._mirror, self._strength = np.ones(3), False, 1.0
        self.follow(mirror=True, strength=1.0)
        self._relaxed = RELAXED
        self._straight = np.zeros(5)  # turn, nod, tilt, eyes to the side, eyes down
        self._samples, self._first_at = 0, 0.0
        self._finding, self._wants_straight = True, False
        self._last: FaceSeen | None = None
        self._amounts, self._angles = RELAXED, np.zeros(5)
        self._fade, self._gone_s = 0.0, np.inf
        self._mouth_share = 1.0

    def follow(self, mirror: bool, strength: float) -> None:
        self._mirror, self._strength = mirror, strength
        # A seen tilt counts to the person's left shoulder, the body's to its right one.
        self._signs = np.array([-1.0, 1.0, 1.0] if mirror else [1.0, 1.0, -1.0])

    def look_straight(self) -> None:
        """Takes the face of the next step as looking straight ahead and relaxed."""
        self._wants_straight = True

    @property
    def camera_angle(self) -> float | None:
        """How far round from where the user looks the camera stands, in radians to the
        character's own left. None until it is known what looking straight is."""
        if self._finding or not np.isfinite(self._gone_s):
            return None
        return float(-self._straight[0] * self._signs[0])

    def step(self, seen: FaceSeen | None, silent: float, opened: float) -> Followed:
        """`silent` is 1 while there is no voice; `opened` is how far the voice opens the mouth."""
        self._share_the_mouth(silent)
        if seen is not None:
            self._take(seen)
        self._wants_straight = False
        self._gone_s = 0.0 if seen is not None else self._gone_s + 1 / self._fps
        change = (1 if seen is not None else -1) / (FADE_S * self._fps)
        self._fade = min(max(self._fade + change, 0.0), 1.0)
        if self._fade == 0:
            return NOBODY
        return self._followed(self._fade**2 * (3 - 2 * self._fade), opened)

    def _share_the_mouth(self, silent: float) -> None:
        seconds = MOUTH_OPENS_S if silent > self._mouth_share else MOUTH_YIELDS_S
        self._mouth_share += (silent - self._mouth_share) * (1 - np.exp(-1 / self._fps / seconds))

    def _take(self, seen: FaceSeen) -> None:
        if self._gone_s > FORGET_AFTER_S:
            self._finding, self._samples, self._first_at = True, 0, seen.at
        if seen is not self._last:
            self._last = seen
            self._amounts = np.array([seen.shapes.get(name, 0.0) for name in SHAPES])
            self._angles = np.array([seen.turn, seen.nod, seen.tilt, *_eyes(seen.shapes)])
            self._find_straight(seen.at)
        if self._wants_straight:
            self._finding, self._straight = False, self._angles
            self._relaxed = np.minimum(self._amounts, FULL * MOST_RELAXED)
        if self._fade == 0:
            self._start_springs()

    def _find_straight(self, at: float) -> None:
        """The mean of all pictures in the first second."""
        if not self._finding:
            return
        if at - self._first_at > FINDING_STRAIGHT_S and self._samples:
            self._finding = False
            return
        if not self._samples:
            self._straight = np.zeros(5)
        self._samples += 1
        self._straight = self._straight + (self._angles - self._straight) / self._samples

    def _start_springs(self) -> None:
        """A returning face starts where it is, not where the last one was."""
        self._head = Spring(HEAD_S, self._fps, self._head_goal(), stages=1)
        self._eyes = Spring(EYES_S, self._fps, self._eyes_goal(), stages=1)
        goal = self._shapes_goal()
        self._shapes = Spring(SHAPES_S, self._fps, goal, stages=1)
        self._lids = Spring(EYES_S, self._fps, goal[IS_BLINK], stages=1)

    def _head_goal(self) -> np.ndarray:
        return (self._angles - self._straight)[:3] * self._signs * self._strength

    def _eyes_goal(self) -> np.ndarray:
        """The eyes within the head."""
        return (self._angles - self._straight)[3:] * self._signs[:2] * self._strength

    def _shapes_goal(self) -> np.ndarray:
        strength = np.where(IS_BLINK, 1.0, self._strength)
        amounts = (self._amounts - self._relaxed) / (FULL - self._relaxed) * strength
        amounts = np.clip(amounts, 0, 1)
        return amounts[SWAPPED] if self._mirror else amounts

    def _followed(self, share: float, opened: float) -> Followed:
        goal = self._shapes_goal()
        head, eyes = self._head.step(self._head_goal()), self._eyes.step(self._eyes_goal())
        lids = np.clip(self._lids.step(goal[IS_BLINK]), 0, 1)
        room = np.where(IS_MOUTH, self._mouth_share, 1.0)
        room[IS_WITH_THE_VOICE] = 1 - 0.4 * opened
        amounts = np.clip(self._shapes.step(goal), 0, 1) * room * share
        shapes = dict(zip(SHAPES, amounts.tolist(), strict=True))
        for name in BLINKS:
            del shapes[name]
        turn, nod, tilt = (HEAD_LIMITS * np.tanh(head / HEAD_LIMITS) * share).tolist()
        # The body keeps the eyes on the camera while the head turns, so the glance away from it is
        # the direction of the head and the eyes together.
        gaze = np.clip(head[:2] + eyes, -GAZE_LIMITS, GAZE_LIMITS) * share
        return Followed(
            share=share,
            shapes=shapes | _eye_shapes(eyes, share),
            blinks=dict(zip(BLINKS, (lids * share).tolist(), strict=True)),
            turn=turn,
            nod=nod,
            tilt=tilt,
            gaze=gaze,
            opened=shapes["jawOpen"],
        )


def _eyes(shapes: dict[str, float]) -> np.ndarray:
    """Where the eyes point within the head: to the person's own left, and down. Radians."""
    out_left, out_right, in_left, in_right, down_left, down_right, up_left, up_right = (
        shapes.get(name, 0.0) for name in EYE_SHAPES
    )
    left = out_left - in_left + in_right - out_right
    down = down_left + down_right - up_left - up_right
    return np.array([left, down]) / 2 * EYE_REACH


def _eye_shapes(eyes: np.ndarray, share: float) -> dict[str, float]:
    """The same as shapes, for a model that has these."""
    left, down = (np.clip(eyes / EYE_REACH, -1, 1) * share).tolist()
    amounts = (left, -left, -left, left, down, down, -down, -down)
    return {name: max(0.0, value) for name, value in zip(EYE_SHAPES, amounts, strict=True)}
