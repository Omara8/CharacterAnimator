"""Turns the face a camera sees into the character's own: head, eyes, lids, brows and mouth.

Angles follow the channels of the body: a turn above 0 goes to the character's own left, a nod
above 0 goes down, and a tilt above 0 leans to the character's own right shoulder.
"""

from dataclasses import dataclass, field

import numpy as np

from characteranimator.camera.head import angles_from, camera_from
from characteranimator.camera.seen import FaceSeen
from characteranimator.live.spring import Spring
from characteranimator.performance.face import both_sides

FADE_S = 0.4
HEAD_S, SHAPES_S, EYES_S = 0.09, 0.06, 0.035
FINDING_STRAIGHT_S = 1.0  # a head held still for this long is taken as looking straight ahead
STILL = 0.12  # radians that it may move meanwhile
TURNED_AWAY = np.radians(
    [12, 28]
)  # from the camera: one half of the face starts to hide, is hidden
SETTLE_S = 6.0  # how slowly the usual look of the lids and of closed lips is found out
SHUT = 0.42  # a blink from here on says nothing about how open the eyes usually are
CLOSED_LIPS = ("mouthShrug", "mouthPress", "mouthRoll")  # an open mouth has none of these
COMES_ROUND_S = 8.0  # how slowly a character filmed like the user follows a camera that is moved
# Who seems to look up by this many radians, for longer than this, looks ahead over a low camera.
SEEMS_UP, SEEMS_UP_FOR_S = 0.05, 2.0
UP_COMES_ROUND_S = 1.0  # how slowly that becomes straight ahead
LONGEST_GAP_S = 0.5  # between two pictures; after more, nothing is known about the time between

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
LOOKS_DOWN_S = 0.4  # a blink is over before this counts it as looking down
DOWN_FROM, LIDS_FOLLOW = 0.15, 0.8  # from where on lids go down with the eyes, and how much
LEAST_BLINK = 0.2  # from an open eye to a shut one, however far down it looks
YIELDS = ("mouthSmile", "mouthFrown")  # these pull less at a mouth that is open
BLINKS = both_sides("eyeBlink*")
EYE_SHAPES = tuple(
    one for way in ("Out", "In", "Down", "Up") for one in both_sides(f"eyeLook{way}*")
)
EYE_REACH = np.array([0.5, 0.4])  # radians to the side and up or down at a full eyeLook shape
HEAD_LIMITS = np.array([0.90, 0.60, 0.55])  # turn, nod, tilt
FREELY = 0.7  # of a limit: up to here the head goes exactly as far as the person's
GAZE_LIMITS = np.array([0.9, 0.6])
# Of turn, nod, tilt, eyes to the side and eyes down.
IS_HEAD = np.array([True, True, True, False, False])
UP_AND_DOWN = np.array([False, True, False, False, True])

SHAPES = tuple(one for name in RANGES for one in both_sides(name))


PAIRS = np.array(
    [[SHAPES.index(one) for one in both_sides(name)] for name in RANGES if name.endswith("*")]
)  # the person's own left, then the right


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
DOWN = both_sides("eyeLookDown*")
IS_CLOSED_LIPS = np.array([name.startswith(CLOSED_LIPS) for name in SHAPES])
YIELDS_TO_OPEN = np.array([name.startswith(YIELDS) for name in SHAPES])
JAW = SHAPES.index("jawOpen")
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
        self._relaxed, self._full = RELAXED, FULL
        self._down = np.zeros(2)  # how far each eye has looked down lately
        self._straight = np.zeros(5)  # turn, nod, tilt, eyes to the side, eyes down
        self._lately: list[tuple[float, np.ndarray]] = []  # when, and the angles
        self._finding, self._wants_straight = True, False
        self._comes_round = False
        self._up_for = np.zeros(5)  # seconds that each of these has seemed to look up
        self._last: FaceSeen | None = None
        self._amounts, self._angles = RELAXED, np.zeros(5)
        self._hidden = np.zeros(2)  # how far the camera cannot see the left and right half
        self._fade, self._gone_s = 0.0, np.inf

    def follow(self, mirror: bool, strength: float) -> None:
        self._mirror, self._strength = mirror, strength
        # A seen tilt counts to the person's left shoulder, the body's to its right one.
        self._signs = np.array([-1.0, 1.0, 1.0] if mirror else [1.0, 1.0, -1.0])

    def come_round(self, comes_round: bool) -> None:
        """Whether straight ahead slowly becomes the way the head is held most, so that the place
        of the camera stays right when it is moved. A lasting look up always becomes it."""
        self._comes_round = comes_round

    def look_straight(self) -> None:
        """Takes the face of the next step as looking straight ahead and relaxed."""
        self._wants_straight = True

    def find_straight(self) -> None:
        """Another camera is used: what is straight ahead has to be found out again."""
        self._finding, self._lately = True, []

    @property
    def straight(self) -> np.ndarray | None:
        """How the camera sees a head that looks straight ahead: turn, nod and tilt. None until
        that is known."""
        return None if self._finding else self._straight[:3]

    @property
    def camera_place(self) -> tuple[float, float] | None:
        """Where the camera stands, round to the user's own left and above the eyes, in radians.
        None until it is known what looking straight is."""
        return None if self._finding else camera_from(self._straight[:3])

    def step(self, seen: FaceSeen | None, opened: float) -> Followed:
        """`opened` is how far the voice opens the mouth."""
        if seen is not None:
            self._take(seen)
        self._wants_straight = False
        self._gone_s = 0.0 if seen is not None else self._gone_s + 1 / self._fps
        change = (1 if seen is not None else -1) / (FADE_S * self._fps)
        self._fade = min(max(self._fade + change, 0.0), 1.0)
        if self._fade == 0:
            return NOBODY
        return self._followed(self._fade**2 * (3 - 2 * self._fade), opened)

    def _take(self, seen: FaceSeen) -> None:
        if seen is not self._last:
            gap = seen.at - self._last.at if self._last else 0.0
            self._last = seen
            self._amounts = np.array([seen.shapes.get(name, 0.0) for name in SHAPES])
            self._open_lids(seen, gap)
            self._hidden = _hidden_sides(seen.turn)
            eyes = _eyes(seen.shapes, self._hidden)
            self._angles = np.array([seen.turn, seen.nod, seen.tilt, *eyes])
            self._settle(gap)
            self._find_straight(seen.at)
            if not self._finding:
                self._come_round(gap)
        if self._wants_straight:
            self._finding, self._straight = False, self._angles
            self._relaxed = np.minimum(self._amounts, self._full * MOST_RELAXED)
        if self._fade == 0:
            self._start_springs()

    def _find_straight(self, at: float) -> None:
        """Until the head was held still, the middle of what was seen lately has to do. What comes
        round anyway does not wait for that."""
        if not self._finding:
            return
        self._lately = [one for one in self._lately if at - one[0] <= FINDING_STRAIGHT_S]
        is_long = bool(self._lately) and at - self._lately[0][0] >= FINDING_STRAIGHT_S * 0.9
        self._lately.append((at, self._angles))
        angles = np.array([angles for _at, angles in self._lately])
        self._straight = angles.mean(axis=0)
        is_still = np.ptp(angles[:, :3], axis=0).max() < STILL
        self._finding = not (is_long and (is_still or self._comes_round))

    def _open_lids(self, seen: FaceSeen, gap: float) -> None:
        """Lids go down with eyes that look down, which is no blink."""
        down = np.array([seen.shapes.get(name, 0.0) for name in DOWN])
        share = 1 - np.exp(-gap / LOOKS_DOWN_S) if 0 < gap < LONGEST_GAP_S else 1.0
        self._down = self._down + (down - self._down) * share
        lowered = LIDS_FOLLOW * np.maximum(self._down - DOWN_FROM, 0)
        self._amounts[IS_BLINK] -= lowered
        self._full = FULL.copy()
        least = RELAXED[IS_BLINK] + LEAST_BLINK
        self._full[IS_BLINK] = np.maximum(FULL[IS_BLINK] - lowered, least)

    def _settle(self, gap: float) -> None:
        """Seen from below or the side, open eyes look partly closed and resting lips pressed."""
        share = 1 - np.exp(-min(gap, LONGEST_GAP_S) / SETTLE_S)
        settles = IS_CLOSED_LIPS | (IS_BLINK & (self._amounts < SHUT))
        usual = self._relaxed + (self._amounts - self._relaxed) * share * settles
        self._relaxed = np.minimum(usual, self._full * MOST_RELAXED)

    def _come_round(self, gap: float) -> None:
        gap = min(gap, LONGEST_GAP_S)
        moved = self._angles - self._straight
        is_lasting = self._up_for > SEEMS_UP_FOR_S  # and goes on until nothing of it is left
        seems_up = UP_AND_DOWN & (moved < np.where(is_lasting, 0.0, -SEEMS_UP))
        self._up_for = np.where(seems_up, self._up_for + gap, 0.0)
        shares = (1 - np.exp(-gap / COMES_ROUND_S)) * (IS_HEAD & self._comes_round)
        shares[self._up_for > SEEMS_UP_FOR_S] = 1 - np.exp(-gap / UP_COMES_ROUND_S)
        self._straight = self._straight + moved * shares

    def _start_springs(self) -> None:
        """A returning face starts where it is, not where the last one was."""
        self._head = Spring(HEAD_S, self._fps, self._head_goal(), stages=1)
        self._eyes = Spring(EYES_S, self._fps, self._eyes_goal(), stages=1)
        goal = self._shapes_goal()
        self._shapes = Spring(SHAPES_S, self._fps, goal, stages=1)
        self._lids = Spring(EYES_S, self._fps, goal[IS_BLINK], stages=1)

    def _head_goal(self) -> np.ndarray:
        moved = angles_from(self._straight[:3], self._angles[:3])
        return moved * self._signs * min(self._strength, 1.0)

    def _eyes_goal(self) -> np.ndarray:
        """The eyes within the head."""
        moved = (self._angles - self._straight)[3:]
        return moved * self._signs[:2] * min(self._strength, 1.0)

    def _shapes_goal(self) -> np.ndarray:
        strength = np.where(IS_BLINK, 1.0, self._strength)
        amounts = (self._amounts - self._relaxed) / (self._full - self._relaxed) * strength
        amounts = _like_the_seen_half(np.clip(amounts, 0, 1), self._hidden)
        return amounts[SWAPPED] if self._mirror else amounts

    def _followed(self, share: float, opened: float) -> Followed:
        goal = self._shapes_goal()
        head, eyes = self._head.step(self._head_goal()), self._eyes.step(self._eyes_goal())
        lids = np.clip(self._lids.step(goal[IS_BLINK]), 0, 1)
        amounts = np.clip(self._shapes.step(goal), 0, 1)
        opened = max(opened, float(amounts[JAW]))
        amounts *= (1 - 0.4 * opened * YIELDS_TO_OPEN) * (1 - opened * IS_CLOSED_LIPS) * share
        shapes = dict(zip(SHAPES, amounts.tolist(), strict=True))
        for name in BLINKS:
            del shapes[name]
        turn, nod, tilt = (_within_limits(head) * share).tolist()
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


def _within_limits(head: np.ndarray) -> np.ndarray:
    """Slows down softly before a limit and never passes it."""
    free = HEAD_LIMITS * FREELY
    beyond = np.maximum(np.abs(head) - free, 0) / (HEAD_LIMITS - free)
    return np.clip(head, -free, free) + np.sign(head) * (HEAD_LIMITS - free) * np.tanh(beyond)


def _hidden_sides(turn: float) -> np.ndarray:
    """How far the left and the right half of a face turned like this are out of sight, 0 to 1."""
    start, end = TURNED_AWAY
    share = np.clip((abs(turn) - start) / (end - start), 0, 1)
    share = share**2 * (3 - 2 * share)
    return np.array([share, 0.0] if turn > 0 else [0.0, share])


def _like_the_seen_half(amounts: np.ndarray, hidden: np.ndarray) -> np.ndarray:
    """What the camera cannot see does the same as the other side."""
    pairs = amounts[PAIRS]
    result = amounts.copy()
    result[PAIRS] = pairs * (1 - hidden) + pairs[:, ::-1] * hidden
    return result


def _eyes(shapes: dict[str, float], hidden: np.ndarray) -> np.ndarray:
    """Where the eyes point within the head: to the person's own left, and down. Radians."""
    out_left, out_right, in_left, in_right, down_left, down_right, up_left, up_right = (
        shapes.get(name, 0.0) for name in EYE_SHAPES
    )
    each = np.array(
        [[out_left - in_left, down_left - up_left], [in_right - out_right, down_right - up_right]]
    )
    return (1 - hidden) @ each / (1 - hidden).sum() * EYE_REACH


def _eye_shapes(eyes: np.ndarray, share: float) -> dict[str, float]:
    """The same as shapes, for a model that has these."""
    left, down = (np.clip(eyes / EYE_REACH, -1, 1) * share).tolist()
    amounts = (left, -left, -left, left, down, down, -down, -down)
    return {name: max(0.0, value) for name, value in zip(EYE_SHAPES, amounts, strict=True)}
