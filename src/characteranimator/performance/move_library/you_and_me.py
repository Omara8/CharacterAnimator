"""The viewer, the speaker, and hello and goodbye."""

from characteranimator.performance.move import (
    HandKey,
    Lean,
    Move,
    both_hands,
    one_hand,
)
from characteranimator.performance.vocabulary import Meaning as M

YOU_AND_ME: tuple[Move, ...] = (
    Move(
        "point at you",
        "Points at the viewer",
        (M.YOU,),
        one_hand("point"),
        (Lean(-0.3, 0.6, forward=0.11, twist=0.10),),
    ),
    Move(
        "open hand to you",
        "Holds an open hand out to the viewer",
        (M.YOU, M.EXPLAIN),
        one_hand("to_you"),
        (Lean(-0.3, 0.6, forward=0.07),),
    ),
    Move(
        "hand on chest",
        "One hand on the chest: me, honestly",
        (M.ME, M.GREET),
        one_hand("chest"),
        (Lean(-0.3, 0.7, head_nod=0.06, side=0.03),),
    ),
    Move(
        "both on chest",
        "Both hands on the chest",
        (M.ME,),
        both_hands("chest"),
        (Lean(-0.3, 0.7, forward=-0.03),),
    ),
    Move(
        "from me to you",
        "Hand goes from the chest out to the viewer",
        (M.ME, M.YOU),
        (HandKey(-0.4, right="chest"), HandKey(0.2, right="to_you")),
        (Lean(-0.3, 0.3, head_nod=0.04), Lean(0.2, 0.5, forward=0.08)),
    ),
    Move(
        "wave",
        "Waves hello or goodbye",
        (M.GREET,),
        one_hand("wave"),
        (Lean(-0.3, 0.9, side=-0.03, head_tilt=0.09),),
        wag=0.5,
    ),
    Move(
        "tip the hat",
        "Touches the brim of the hat (for characters that wear one)",
        (),
        one_hand("hat"),
        (Lean(-0.3, 0.8, head_nod=0.10),),
    ),
)
