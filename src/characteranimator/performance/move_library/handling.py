"""Giving, taking, making and joining things that are not there."""

from characteranimator.performance.move import (
    WIND_UP,
    HandKey,
    Lean,
    Move,
    both_hands,
)
from characteranimator.performance.vocabulary import Meaning as M

HANDLING: tuple[Move, ...] = (
    Move(
        "hand it over",
        "Both hands pass something to the viewer",
        (M.GIVE,),
        (HandKey(WIND_UP, "take_in", "take_in"), HandKey(-0.12, "give", "give")),
        (Lean(-0.1, 0.7, forward=0.12, head_nod=0.05),),
    ),
    Move(
        "pass it aside",
        "One hand passes something out to the side",
        (M.GIVE,),
        (HandKey(WIND_UP, right="take_in"), HandKey(-0.12, right="wide")),
        (Lean(-0.1, 0.6, twist=-0.16, forward=0.05, head_turn=-0.14),),
    ),
    Move(
        "offer it",
        "One hand reaches out with something on the palm",
        (M.GIVE, M.PRESENT),
        (HandKey(WIND_UP, right="take_in"), HandKey(-0.12, right="give")),
        (Lean(-0.1, 0.6, forward=0.10, twist=0.08, head_nod=0.04),),
    ),
    Move(
        "pull it in",
        "Reaches out and pulls something in",
        (M.TAKE,),
        (HandKey(WIND_UP, right="give"), HandKey(-0.1, right="take_in")),
        (Lean(-0.55, 0.2, forward=0.08), Lean(-0.05, 0.6, forward=-0.05, twist=0.08)),
    ),
    Move(
        "keep both",
        "Gathers something in with both hands",
        (M.TAKE, M.TOTAL),
        (HandKey(WIND_UP, "offer", "offer"), HandKey(-0.12, "take_in", "take_in")),
        (Lean(-0.05, 0.6, forward=-0.04, shrug=0.15),),
    ),
    Move(
        "pick it up",
        "Picks something up with the fingertips",
        (M.MAKE, M.TAKE),
        (HandKey(-0.55, right="pick"), HandKey(-0.12, right="pick_up")),
        (Lean(-0.5, 0.2, forward=0.09, head_nod=0.08), Lean(-0.05, 0.4, forward=0.02)),
    ),
    Move(
        "shape it",
        "Both hands turn and shape something in the air",
        (M.MAKE,),
        (
            HandKey(-0.5, "hold_near", "stack"),
            HandKey(-0.1, "stack", "hold_near"),
            HandKey(0.3, "hold_wide", "hold_wide"),
        ),
        (Lean(-0.4, 0.8, forward=0.07, head_nod=0.05),),
    ),
    Move(
        "push the button",
        "One finger presses down on something",
        (M.MAKE,),
        (HandKey(-0.5, right="one"), HandKey(-0.14, right="point_down")),
        (Lean(-0.2, 0.4, forward=0.08, head_nod=0.07),),
    ),
    Move(
        "lock together",
        "Both hands come together and clasp",
        (M.TOGETHER, M.YES),
        (HandKey(WIND_UP, "hold_wide", "hold_wide"), HandKey(-0.14, "clasp", "clasp")),
        (Lean(-0.1, 0.6, forward=0.05, head_nod=0.06),),
    ),
    Move(
        "bring it together",
        "Both arms come in from wide to the middle",
        (M.TOTAL, M.TOGETHER),
        (HandKey(WIND_UP, "wide", "wide"), HandKey(-0.12, "hold_near", "hold_near")),
        (Lean(-0.1, 0.6, forward=0.07, head_nod=0.05),),
    ),
    Move(
        "side by side",
        "Two flat hands set two things next to each other",
        (M.TOGETHER, M.CONTRAST),
        both_hands("slice_low"),
        (Lean(-0.3, 0.6, forward=0.07, head_nod=0.05),),
    ),
)
