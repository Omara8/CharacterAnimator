"""What a move is made of: keys for the hands and swells of the body, and short ways to write them.

A move is written for one side; mirroring gives the other. Times are seconds from the word it
lands on.
"""

from dataclasses import dataclass, replace

from characteranimator.performance.vocabulary import Meaning

ARRIVE = -0.32  # start this long before the word, so the hand gets there on it
WIND_UP = -0.62


@dataclass(frozen=True)
class HandKey:
    """From `at` on, each named hand heads for its pose. None leaves that hand alone."""

    at: float
    left: str | None = None
    right: str | None = None
    on_second: bool = False  # time from the comparison's second word instead


@dataclass(frozen=True)
class Lean:
    """A swell of the body: rises at `at`, holds, and lets go. Angles in radians, sink in metres."""

    at: float
    hold: float
    forward: float = 0.0
    side: float = 0.0
    twist: float = 0.0
    shrug: float = 0.0
    sink: float = 0.0
    hip: float = 0.0
    head_nod: float = 0.0
    head_turn: float = 0.0
    head_tilt: float = 0.0
    shake: float = 0.0  # a repeated side-to-side head shake


BODY_CHANNELS = (
    *("forward", "side", "twist", "shrug", "sink", "hip"),
    *("head_nod", "head_turn", "head_tilt", "shake"),
)
MIRRORED_CHANNELS = ("side", "twist", "hip", "head_turn", "head_tilt")


@dataclass(frozen=True)
class Move:
    name: str
    about: str  # what it looks like, for the list of script tags
    meanings: tuple[Meaning, ...]
    hands: tuple[HandKey, ...]
    body: tuple[Lean, ...] = ()
    wag: float = 0.0  # side-to-side swing of the moving hands: a wagging finger, a wave
    needs_second: bool = False

    def mirrored(self) -> "Move":
        return replace(
            self,
            hands=tuple(replace(k, left=k.right, right=k.left) for k in self.hands),
            body=tuple(
                replace(b, **{name: -getattr(b, name) for name in MIRRORED_CHANNELS})
                for b in self.body
            ),
        )


# For moves of the head and body alone: both hands stay as they are.
HANDS_AS_THEY_ARE = (HandKey(ARRIVE),)


def one_hand(name: str, at: float = ARRIVE) -> tuple[HandKey, ...]:
    return (HandKey(at, right=name),)


def both_hands(name: str, at: float = ARRIVE) -> tuple[HandKey, ...]:
    return (HandKey(at, name, name),)


def two_hands(left: str, right: str, at: float = ARRIVE) -> tuple[HandKey, ...]:
    return (HandKey(at, left, right),)


def up_and_down(high: str, low: str, *times: float, both: bool = False) -> tuple[HandKey, ...]:
    """Up and down on each time given: a chop, a stamp of the fist."""
    keys = []
    for time in times:
        for at, pose in ((time + ARRIVE - 0.2, high), (time + ARRIVE + 0.1, low)):
            keys.append(HandKey(at, pose if both else None, pose))
    return tuple(keys)


def held(left: str | None, right: str | None, until: float = 1.4) -> tuple[HandKey, ...]:
    """A pose to stay in while talking. The next move waits until it is over."""
    return (HandKey(ARRIVE, left, right), HandKey(until, left, right))


def repeated(
    *poses: tuple[str | None, str | None], every: float, times: int, start: float = ARRIVE
) -> tuple[HandKey, ...]:
    """Goes through pairs of (left, right) poses again and again."""
    steps = enumerate(poses * times)
    return tuple(HandKey(round(start + i * every, 2), *pose) for i, pose in steps)
