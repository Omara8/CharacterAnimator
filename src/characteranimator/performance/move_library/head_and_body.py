"""Moves without the hands, which stay as they are."""

from characteranimator.performance.move import HANDS_AS_THEY_ARE, Lean, Move

HEAD_AND_BODY: tuple[Move, ...] = (
    Move(
        "nod",
        "Nods the head three times",
        (),
        HANDS_AS_THEY_ARE,
        tuple(Lean(at, 0.05, head_nod=0.24) for at in (-0.2, 0.3, 0.8)),
    ),
    Move(
        "shake the head",
        "Shakes the head from side to side",
        (),
        HANDS_AS_THEY_ARE,
        (Lean(-0.2, 1.1, shake=0.24, head_nod=0.04),),
    ),
    Move(
        "look around",
        "Looks to one side, then to the other",
        (),
        HANDS_AS_THEY_ARE,
        (
            Lean(-0.4, 0.5, head_turn=0.55, twist=0.12, forward=0.03),
            Lean(0.6, 0.6, head_turn=-0.55, twist=-0.12, forward=0.03),
        ),
    ),
    Move(
        "look up",
        "Tips the head back and looks up",
        (),
        HANDS_AS_THEY_ARE,
        (Lean(-0.3, 1.1, head_nod=-0.32, forward=-0.04, head_tilt=0.06),),
    ),
    Move(
        "small bow",
        "Bows from the waist: thank you",
        (),
        HANDS_AS_THEY_ARE,
        (Lean(-0.3, 0.5, forward=0.36, head_nod=0.32),),
    ),
    Move(
        "lean in",
        "Leans in close and stays there",
        (),
        HANDS_AS_THEY_ARE,
        (Lean(-0.3, 1.5, forward=0.22, sink=0.02, head_nod=0.05),),
    ),
    Move(
        "tilt the head",
        "Tilts the head to one side, puzzled",
        (),
        HANDS_AS_THEY_ARE,
        (Lean(-0.3, 1.2, head_tilt=0.24, head_turn=0.06),),
    ),
    Move(
        "sigh",
        "Shoulders rise with a deep breath, then drop",
        (),
        HANDS_AS_THEY_ARE,
        (
            Lean(-0.5, 0.4, shrug=0.6, forward=-0.07, head_nod=-0.06),
            Lean(0.35, 0.7, forward=0.08, sink=0.02, head_nod=0.14),
        ),
    ),
    Move(
        "look twice",
        "Looks away, then snaps back: wait, what?",
        (),
        HANDS_AS_THEY_ARE,
        (
            Lean(-0.7, 0.45, head_turn=-0.45, twist=-0.08),
            Lean(0.15, 0.7, forward=0.14, head_tilt=0.09, shrug=0.15),
        ),
    ),
)
