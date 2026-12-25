"""Small movements for stressed words that have no meaning of their own."""

from characteranimator.performance.move import (
    HandKey,
    Lean,
    Move,
    both_hands,
    one_hand,
    two_hands,
)
from characteranimator.performance.vocabulary import Meaning as M

SMALL: tuple[Move, ...] = (
    Move(
        "beat",
        "A small beat with one hand",
        (M.BEAT,),
        one_hand("ready"),
        (Lean(-0.1, 0.25, head_nod=0.05, forward=0.03),),
    ),
    Move(
        "beat both",
        "A small beat with both hands",
        (M.BEAT,),
        both_hands("ready"),
        (Lean(-0.1, 0.3, forward=0.05),),
    ),
    Move(
        "small press",
        "One hand presses down lightly",
        (M.BEAT,),
        one_hand("press"),
        (Lean(-0.1, 0.3, forward=0.04, side=-0.03),),
    ),
    Move(
        "half open",
        "One hand opens towards the viewer",
        (M.BEAT,),
        one_hand("to_you"),
        (Lean(-0.1, 0.4, hip=-0.025),),
    ),
    Move(
        "roll it out",
        "One hand turns over and opens",
        (M.BEAT, M.NEXT),
        (
            HandKey(-0.45, right="take_in"),
            HandKey(-0.15, right="ready"),
            HandKey(0.1, right="to_you"),
        ),
        (Lean(-0.2, 0.4, head_tilt=0.05, side=-0.02),),
    ),
    Move(
        "tap the palm",
        "One hand taps the other palm",
        (M.BEAT, M.EXPLAIN),
        (HandKey(-0.6, "give", "slice_high"), HandKey(-0.14, "give", "press")),
        (Lean(-0.1, 0.4, forward=0.06, head_nod=0.06),),
    ),
    Move(
        "precise point",
        "Finger and thumb together, making a fine point",
        (M.BEAT, M.EXPLAIN),
        one_hand("pinch"),
        (Lean(-0.1, 0.3, forward=0.03, head_nod=0.04),),
    ),
    Move(
        "loose hands",
        "Both hands open softly, low in front",
        (M.BEAT,),
        two_hands("ready", "offer"),
        (Lean(-0.1, 0.4, hip=0.02, twist=0.05),),
    ),
    Move(
        "hands meet",
        "Both hands come together in front",
        (M.BEAT,),
        both_hands("clasp"),
        (Lean(-0.1, 0.4, head_tilt=0.04, forward=0.03),),
    ),
    Move(
        "side chop",
        "The edge of one hand marks the word",
        (M.BEAT,),
        one_hand("slice_low"),
        (Lean(-0.1, 0.3, forward=0.05, head_nod=0.05),),
    ),
    Move(
        "loose fist",
        "One loose fist marks the word",
        (M.BEAT,),
        one_hand("fist_low"),
        (Lean(-0.1, 0.3, forward=0.05, twist=0.05),),
    ),
    Move(
        "soft point",
        "One finger points down at the matter at hand",
        (M.BEAT, M.PRESENT),
        one_hand("point_down"),
        (Lean(-0.1, 0.3, head_nod=0.05, side=-0.02),),
    ),
)
