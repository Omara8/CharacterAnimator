"""How big, how much and how many coins."""

from characteranimator.performance.move import (
    WIND_UP,
    HandKey,
    Lean,
    Move,
    both_hands,
    one_hand,
    two_hands,
)
from characteranimator.performance.vocabulary import Meaning as M

SIZE_AND_MONEY: tuple[Move, ...] = (
    Move(
        "open arms",
        "Opens both arms wide",
        (M.BIG, M.ALL, M.GREET),
        both_hands("wide"),
        (Lean(-0.3, 0.8, forward=-0.06),),
    ),
    Move(
        "grow it",
        "Hands start close together and spread apart",
        (M.BIG, M.RISE),
        (HandKey(WIND_UP, "hold_near", "hold_near"), HandKey(-0.1, "hold_wide", "hold_wide")),
        (Lean(-0.5, 0.2, forward=0.07, sink=0.02), Lean(0.0, 0.7, forward=-0.05)),
    ),
    Move(
        "tower",
        "One flat hand high above the other, showing how tall it is",
        (M.BIG, M.AMOUNT),
        two_hands("level_low", "level_high"),
        (Lean(-0.3, 0.7, side=-0.05, forward=-0.05, head_tilt=0.06),),
    ),
    Move(
        "sweep across",
        "One hand sweeps from the other side all the way out",
        (M.ALL, M.GO),
        (HandKey(WIND_UP, right="crossed"), HandKey(-0.12, right="wide")),
        (
            Lean(-0.5, 0.2, twist=0.16),
            Lean(-0.05, 0.7, twist=-0.18, side=-0.03, head_turn=-0.12),
        ),
    ),
    Move(
        "clear the table",
        "Both flat hands sweep from the middle to the sides",
        (M.ALL, M.NO),
        (HandKey(WIND_UP, "press", "press"), HandKey(-0.12, "sweep", "sweep")),
        (Lean(-0.4, 0.7, forward=0.07, head_nod=0.04),),
    ),
    Move(
        "pinch",
        "Shows a tiny gap between finger and thumb",
        (M.SMALL,),
        one_hand("pinch"),
        (Lean(-0.3, 0.7, forward=0.08, head_tilt=0.07),),
    ),
    Move(
        "squeeze it small",
        "Hands start apart and close in on something small",
        (M.SMALL, M.HALF),
        (HandKey(WIND_UP, "hold_wide", "hold_wide"), HandKey(-0.18, "hold_near", "hold_near")),
        (Lean(-0.3, 0.6, forward=0.07, shrug=0.25, sink=0.015),),
    ),
    Move(
        "low to the ground",
        "One flat hand shows a low height",
        (M.SMALL, M.FALL),
        one_hand("level_low"),
        (Lean(-0.3, 0.6, sink=0.03, forward=0.06, side=-0.05, head_nod=0.06),),
    ),
    Move(
        "hold the amount",
        "Holds an invisible box between both hands",
        (M.AMOUNT, M.EXPLAIN),
        both_hands("hold_wide"),
        (Lean(-0.3, 0.6, forward=0.05, head_nod=0.04),),
    ),
    Move(
        "put it on the table",
        "One hand lays something down flat",
        (M.AMOUNT, M.PRESENT, M.MAKE),
        (HandKey(WIND_UP, right="take_in"), HandKey(-0.14, right="press")),
        (Lean(-0.2, 0.5, forward=0.08, side=-0.03, head_nod=0.05),),
    ),
    Move(
        "stack it up",
        "Flat hands stack one level on top of the other",
        (M.AMOUNT, M.TOTAL, M.RISE),
        (HandKey(-0.55, left="level_low"), HandKey(-0.14, right="stack")),
        (Lean(-0.3, 0.6, head_nod=0.04, side=-0.03),),
    ),
    Move(
        "rub the fingers",
        "Rubs thumb and fingers together: money",
        (M.MONEY,),
        one_hand("rub"),
        (Lean(-0.3, 0.7, side=-0.04, head_tilt=-0.07),),
        wag=0.25,
    ),
    Move(
        "count it into the palm",
        "One hand puts down notes into the other",
        (M.MONEY, M.AMOUNT),
        (
            HandKey(-0.55, "give", "pick_up"),
            HandKey(-0.16, "give", "pick"),
            HandKey(0.14, right="pick_up"),
            HandKey(0.38, right="pick"),
        ),
        (Lean(-0.2, 0.6, forward=0.06, head_nod=0.09),),
    ),
    Move(
        "pat the pocket",
        "One hand pats the belt, where the wallet is",
        (M.MONEY, M.TAKE),
        one_hand("belt"),
        (Lean(-0.3, 0.7, hip=-0.03, side=-0.05, head_tilt=-0.05),),
    ),
)
