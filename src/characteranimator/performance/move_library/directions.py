"""Rising, sinking and the other side of things."""

from characteranimator.performance.move import (
    ARRIVE,
    WIND_UP,
    HandKey,
    Lean,
    Move,
)
from characteranimator.performance.vocabulary import Meaning as M

DIRECTIONS: tuple[Move, ...] = (
    Move(
        "other hand",
        "Lets one hand drop and offers the other",
        (M.CONTRAST,),
        (HandKey(ARRIVE, left="offer", right="rest"),),
        (Lean(-0.3, 0.8, hip=0.03, side=0.05, twist=0.12, head_turn=0.08),),
    ),
    Move(
        "lift",
        "One flat hand rises",
        (M.RISE,),
        (HandKey(WIND_UP, right="level_low"), HandKey(-0.1, right="level_high")),
        (Lean(-0.55, 0.2, sink=0.03), Lean(-0.05, 0.6, forward=-0.05, side=-0.03)),
    ),
    Move(
        "raise it with both hands",
        "Both palms lift something up",
        (M.RISE,),
        (HandKey(WIND_UP, "give", "give"), HandKey(-0.1, "lift_high", "lift_high")),
        (Lean(-0.55, 0.2, sink=0.03), Lean(-0.05, 0.6, forward=-0.06, head_nod=-0.05)),
    ),
    Move(
        "sink",
        "One flat hand goes down, and the body with it",
        (M.FALL,),
        (HandKey(WIND_UP, right="level_high"), HandKey(-0.14, right="press")),
        (Lean(-0.1, 0.6, sink=0.035, forward=0.07, head_nod=0.08),),
    ),
)
