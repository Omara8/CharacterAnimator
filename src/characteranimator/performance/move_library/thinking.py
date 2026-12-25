"""Questions, doubts and bright ideas."""

from characteranimator.performance.move import (
    ARRIVE,
    HandKey,
    Lean,
    Move,
    both_hands,
    one_hand,
)
from characteranimator.performance.vocabulary import Meaning as M

THINKING: tuple[Move, ...] = (
    Move(
        "shrug",
        "Shrugs with both palms up",
        (M.QUESTION, M.UNSURE),
        both_hands("shrug"),
        (Lean(-0.3, 1.0, shrug=1.0, head_tilt=0.12, forward=-0.03),),
    ),
    Move(
        "half a shrug",
        "Shrugs with one palm up and a tilted head",
        (M.UNSURE, M.QUESTION),
        one_hand("shrug"),
        (Lean(-0.3, 0.9, shrug=0.6, head_tilt=-0.13, side=0.03),),
    ),
    Move(
        "ask with one hand",
        "Leans in with one open palm: well?",
        (M.QUESTION,),
        one_hand("offer"),
        (Lean(-0.3, 1.0, forward=0.10, side=-0.05, head_tilt=-0.11, hip=0.02),),
    ),
    Move(
        "ask with both hands",
        "Leans in with both palms open: how come?",
        (M.QUESTION,),
        both_hands("offer"),
        (Lean(-0.3, 1.0, forward=0.09, shrug=0.3, head_tilt=0.10),),
    ),
    Move(
        "hand to chin",
        "Thinks with a hand at the chin",
        (M.THINK, M.QUESTION),
        one_hand("chin"),
        (Lean(-0.3, 1.1, head_tilt=0.09, head_turn=0.12, head_nod=0.04, hip=0.025),),
    ),
    Move(
        "weigh it up",
        "Two palms go up and down like scales",
        (M.THINK, M.CONTRAST, M.UNSURE),
        (HandKey(ARRIVE, "offer", "level_low"), HandKey(0.35, "level_low", "offer")),
        (Lean(-0.3, 0.3, side=0.06, hip=0.02), Lean(0.35, 0.5, side=-0.06, hip=-0.02)),
    ),
    Move(
        "tap the temple",
        "One finger at the side of the head: think",
        (M.THINK, M.IDEA),
        one_hand("temple"),
        (Lean(-0.3, 0.8, head_tilt=0.07, forward=0.04),),
    ),
    Move(
        "idea",
        "One finger shoots up: got it",
        (M.IDEA,),
        (HandKey(-0.55, right="ready"), HandKey(-0.16, right="one")),
        (Lean(-0.5, 0.2, sink=0.015), Lean(-0.05, 0.6, forward=-0.05, head_nod=-0.06)),
    ),
    Move(
        "it opens up",
        "Hand opens away from the head, like a thought coming out",
        (M.IDEA, M.SUDDEN),
        (HandKey(-0.6, right="temple"), HandKey(-0.05, right="burst")),
        (Lean(-0.1, 0.6, forward=-0.04, head_tilt=-0.06),),
    ),
)
