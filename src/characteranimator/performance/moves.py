"""The library of moves: what the hands and the whole body do to act out one meaning.

The moves themselves are in `move_library`, one file for each heading. Adding one there is all it
takes: a script can ask for it by name, and the planner uses it for the meanings it lists.
"""

from characteranimator.performance.move import (
    ARRIVE,
    BODY_CHANNELS,
    MIRRORED_CHANNELS,
    WIND_UP,
    HandKey,
    Lean,
    Move,
)
from characteranimator.performance.move_library.acting import ACTING
from characteranimator.performance.move_library.at_the_face import AT_THE_FACE
from characteranimator.performance.move_library.counting import COUNTING
from characteranimator.performance.move_library.directions import DIRECTIONS
from characteranimator.performance.move_library.explaining import EXPLAINING
from characteranimator.performance.move_library.handling import HANDLING
from characteranimator.performance.move_library.head_and_body import HEAD_AND_BODY
from characteranimator.performance.move_library.looking import LOOKING
from characteranimator.performance.move_library.reactions import REACTIONS
from characteranimator.performance.move_library.signs import SIGNS
from characteranimator.performance.move_library.size_and_money import SIZE_AND_MONEY
from characteranimator.performance.move_library.small import SMALL
from characteranimator.performance.move_library.standing import STANDING
from characteranimator.performance.move_library.thinking import THINKING
from characteranimator.performance.move_library.time_and_movement import TIME_AND_MOVEMENT
from characteranimator.performance.move_library.you_and_me import YOU_AND_ME

__all__ = [
    "ARRIVE",
    "BODY_CHANNELS",
    "MIRRORED_CHANNELS",
    "MOVES",
    "MOVE_GROUPS",
    "RELAXED",
    "WIND_UP",
    "HandKey",
    "Lean",
    "Move",
    "move_named",
]

# What the list of tags shows as its headings, in this order. The seeded choice among moves with
# the same meaning follows the order too, so new moves go at the end.
MOVE_GROUPS: dict[str, tuple[Move, ...]] = {
    "Size and money": SIZE_AND_MONEY,
    "Counting and comparing": COUNTING,
    "Handling things": HANDLING,
    "Yes, no and reactions": REACTIONS,
    "Asking and thinking": THINKING,
    "Looking and listening": LOOKING,
    "You and me": YOU_AND_ME,
    "Up, down and either side": DIRECTIONS,
    "Time and movement": TIME_AND_MOVEMENT,
    "Explaining and presenting": EXPLAINING,
    "Small movements": SMALL,
    "Standing still": STANDING,
    "Head and body only": HEAD_AND_BODY,
    "At the face": AT_THE_FACE,
    "Hand signs": SIGNS,
    "Acting it out": ACTING,
}
MOVES: tuple[Move, ...] = tuple(move for group in MOVE_GROUPS.values() for move in group)

# What the hands go back to between moves.
RELAXED: tuple[tuple[str, str], ...] = (
    ("rest", "rest"),
    ("belt", "rest"),
    ("rest", "belt"),
    ("clasp", "clasp"),
    ("rest", "ready"),
)


_BY_NAME = {move.name: move for move in MOVES}


def move_named(name: str) -> Move | None:
    return _BY_NAME.get(name.lower())
