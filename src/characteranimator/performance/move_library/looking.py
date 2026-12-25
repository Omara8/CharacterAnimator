"""Sending the viewer's eyes and ears somewhere."""

from characteranimator.performance.move import (
    Lean,
    Move,
    one_hand,
)
from characteranimator.performance.vocabulary import Meaning as M

LOOKING: tuple[Move, ...] = (
    Move(
        "point at the eye",
        "Points at one eye: watch this",
        (M.LOOK,),
        one_hand("eye"),
        (Lean(-0.3, 0.7, forward=0.09),),
    ),
    Move(
        "over there",
        "Looks and waves a hand to the side",
        (M.LOOK, M.BEHIND, M.GO),
        one_hand("flick"),
        (Lean(-0.35, 0.7, twist=-0.22, head_turn=-0.45, hip=-0.02),),
    ),
    Move(
        "look at that",
        "Points out to the side and looks along the finger",
        (M.LOOK, M.PRESENT, M.HEAR),
        one_hand("point_side"),
        (Lean(-0.3, 0.8, twist=-0.14, head_turn=-0.32, side=-0.03),),
    ),
    Move(
        "hand to the ear",
        "Cups a hand behind the ear",
        (M.HEAR,),
        one_hand("ear"),
        (Lean(-0.3, 0.9, forward=0.08, head_turn=0.22, side=-0.03),),
    ),
    Move(
        "listen here",
        "Leans in with one finger up: listen",
        (M.HEAR, M.WAIT),
        one_hand("one"),
        (Lean(-0.3, 0.8, forward=0.11, head_tilt=-0.10),),
    ),
)
