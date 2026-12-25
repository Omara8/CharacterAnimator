"""The past, what comes next, and things that happen at once."""

from characteranimator.performance.move import (
    WIND_UP,
    HandKey,
    Lean,
    Move,
    one_hand,
)
from characteranimator.performance.vocabulary import Meaning as M

TIME_AND_MOVEMENT: tuple[Move, ...] = (
    Move(
        "thumb over the shoulder",
        "A thumb points back over the shoulder",
        (M.BEHIND,),
        one_hand("behind"),
        (Lean(-0.3, 0.7, twist=-0.18, head_turn=-0.40, side=-0.03),),
    ),
    Move(
        "way back",
        "One hand waves back past the ear: long ago",
        (M.BEHIND,),
        (HandKey(WIND_UP, right="ready"), HandKey(-0.14, right="wave")),
        (Lean(-0.2, 0.7, forward=-0.07, twist=-0.14, head_tilt=-0.08),),
    ),
    Move(
        "roll onwards",
        "One hand rolls forward: and so on",
        (M.NEXT,),
        (
            HandKey(-0.6, right="take_in"),
            HandKey(-0.3, right="slice_high"),
            HandKey(0.0, right="give"),
        ),
        (Lean(-0.3, 0.5, twist=-0.08, forward=0.05),),
    ),
    Move(
        "move it along",
        "Both hands carry something from one side to the other",
        (M.NEXT, M.GO),
        (HandKey(WIND_UP, "hold_wide", "hold_near"), HandKey(-0.1, "hold_near", "hold_wide")),
        (Lean(-0.5, 0.2, twist=0.12, hip=0.02), Lean(-0.05, 0.5, twist=-0.14, hip=-0.025)),
    ),
    Move(
        "burst",
        "Both hands spring open: boom",
        (M.SUDDEN,),
        (HandKey(-0.5, "fist_low", "fist_low"), HandKey(-0.12, "burst", "burst")),
        (Lean(-0.45, 0.15, sink=0.02, forward=0.06), Lean(-0.05, 0.6, forward=-0.08)),
    ),
    Move(
        "jump back",
        "Startled: leans back with one palm up",
        (M.SUDDEN,),
        one_hand("burst"),
        (Lean(-0.25, 0.6, forward=-0.10, shrug=0.4, head_nod=-0.04),),
    ),
)
