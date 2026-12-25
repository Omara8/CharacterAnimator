"""Laying out facts and showing things."""

from characteranimator.performance.move import (
    ARRIVE,
    HandKey,
    Lean,
    Move,
    both_hands,
    one_hand,
)
from characteranimator.performance.vocabulary import Meaning as M

EXPLAINING: tuple[Move, ...] = (
    Move(
        "lay it out",
        "Both flat hands lay the facts on the table",
        (M.EXPLAIN, M.TOTAL),
        both_hands("press"),
        (Lean(-0.3, 0.6, forward=0.09),),
    ),
    Move(
        "set it down here, and here",
        "One hand marks a spot, then the other marks a second",
        (M.EXPLAIN,),
        (HandKey(ARRIVE, right="slice_low"), HandKey(0.35, left="slice_low")),
        (Lean(-0.3, 0.3, twist=-0.08, head_nod=0.05), Lean(0.35, 0.4, twist=0.08)),
    ),
    Move(
        "present",
        "Presents something on one open hand",
        (M.PRESENT, M.EXPLAIN),
        one_hand("offer"),
        (Lean(-0.3, 0.6, twist=-0.10),),
    ),
    Move(
        "present both",
        "Presents something on both open hands",
        (M.PRESENT, M.YOU),
        both_hands("offer"),
        (Lean(-0.3, 0.6, forward=0.05),),
    ),
)
