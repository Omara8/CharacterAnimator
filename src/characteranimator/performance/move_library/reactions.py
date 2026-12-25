"""Agreeing, refusing, cheering and insisting."""

from characteranimator.performance.move import (
    WIND_UP,
    HandKey,
    Lean,
    Move,
    both_hands,
    one_hand,
    up_and_down,
)
from characteranimator.performance.vocabulary import Meaning as M

REACTIONS: tuple[Move, ...] = (
    Move(
        "wag a finger",
        "Wags one finger: no, no",
        (M.NO, M.WRONG),
        one_hand("one"),
        (Lean(-0.2, 0.7, shake=0.09),),
        wag=0.85,
    ),
    Move(
        "palm up, stop",
        "Holds up one flat hand: stop",
        (M.NO, M.WAIT),
        one_hand("stop"),
        (Lean(-0.2, 0.6, forward=-0.05, shake=0.07),),
    ),
    Move(
        "wipe it out",
        "Both hands cross and wipe outwards",
        (M.NO, M.WRONG),
        (HandKey(WIND_UP, "crossed", "crossed"), HandKey(-0.14, "sweep", "sweep")),
        (Lean(-0.5, 0.2, forward=0.07), Lean(-0.1, 0.6, shake=0.08, head_nod=0.04)),
    ),
    Move(
        "hold everything",
        "Both palms up in front: wait",
        (M.WAIT,),
        both_hands("stop"),
        (Lean(-0.3, 0.7, forward=-0.07, sink=0.015),),
    ),
    Move(
        "slow down",
        "Flat hand pats the air downwards",
        (M.WAIT,),
        up_and_down("down", "press", 0.0, 0.45),
        (Lean(-0.2, 0.8, forward=0.05, head_nod=0.05),),
    ),
    Move(
        "thumbs up",
        "One thumb up",
        (M.GOOD, M.YES),
        one_hand("thumb_up"),
        (Lean(-0.3, 0.6, forward=0.05, head_nod=0.08),),
    ),
    Move(
        "chef's kiss",
        "Fingertips at the lips, then the hand opens: delicious",
        (M.GOOD,),
        (HandKey(-0.6, right="lips"), HandKey(0.05, right="to_you")),
        (Lean(-0.5, 0.3, head_nod=0.06), Lean(0.05, 0.6, forward=0.06, head_tilt=0.08)),
    ),
    Move(
        "victory fists",
        "Both fists up in joy",
        (M.GOOD,),
        both_hands("fist_up"),
        (Lean(-0.35, 0.25, sink=0.02), Lean(0.0, 0.6, forward=-0.05)),
    ),
    Move(
        "exactly that",
        "Points at the viewer with a firm nod: exactly",
        (M.YES,),
        one_hand("point"),
        (Lean(-0.2, 0.5, forward=0.08, head_nod=0.12),),
    ),
    Move(
        "throw it away",
        "One hand throws something over to the side",
        (M.WRONG, M.FALL),
        (HandKey(WIND_UP, right="take_in"), HandKey(-0.12, right="flick")),
        (Lean(-0.1, 0.7, twist=-0.20, head_turn=-0.18, shake=0.05),),
    ),
    Move(
        "stamp the fist",
        "One fist comes down twice",
        (M.STRONG,),
        up_and_down("fist", "fist_low", 0.0, 0.45),
        (Lean(-0.2, 0.7, forward=0.12, sink=0.025, head_nod=0.08),),
    ),
    Move(
        "both hands stamp",
        "Both flat hands press down twice",
        (M.STRONG,),
        up_and_down("down", "press", 0.0, 0.5, both=True),
        (Lean(-0.2, 0.8, forward=0.13, sink=0.03, head_nod=0.07),),
    ),
)
