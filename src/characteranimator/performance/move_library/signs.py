"""Signs everybody knows, made with the hands."""

from characteranimator.performance.move import HandKey, Lean, Move, one_hand, repeated, two_hands

SIGNS: tuple[Move, ...] = (
    Move(
        "ok sign",
        "Finger and thumb make a ring: perfect",
        (),
        one_hand("ring"),
        (Lean(-0.3, 0.7, head_nod=0.07, head_tilt=0.05),),
    ),
    Move(
        "thumbs down",
        "One thumb down: bad",
        (),
        one_hand("thumb_down"),
        (Lean(-0.3, 0.8, shake=0.06, forward=0.04),),
    ),
    Move(
        "air quotes",
        "Two fingers of each hand bend twice: so to speak",
        (),
        (
            *repeated(("quote", "quote"), ("quote_bent", "quote_bent"), every=0.24, times=2),
            HandKey(0.64, "quote", "quote"),
        ),
        (Lean(-0.3, 1.0, head_tilt=0.09, forward=0.03),),
    ),
    Move(
        "check the time",
        "Lifts one wrist and looks at the watch",
        (),
        one_hand("wristwatch"),
        (Lean(-0.2, 1.0, head_nod=0.34, head_turn=-0.08, forward=0.03),),
    ),
    Move(
        "point up",
        "Points straight up and looks there",
        (),
        one_hand("point_up"),
        (Lean(-0.3, 0.9, head_nod=-0.26, head_turn=-0.12, forward=-0.03),),
    ),
    Move(
        "come here",
        "Beckons with the fingers of one hand",
        (),
        repeated((None, "come"), (None, "come_bent"), every=0.28, times=3),
        (Lean(-0.3, 1.4, forward=0.06, head_tilt=-0.07),),
    ),
    Move(
        "so-so",
        "Tilts a flat hand from side to side: not sure",
        (),
        repeated((None, "tilt_in"), (None, "tilt_out"), every=0.3, times=3),
        (Lean(-0.3, 1.3, head_tilt=0.10, side=0.02),),
    ),
    Move(
        "make a frame",
        "Fingers and thumbs make a picture frame",
        (),
        two_hands("frame_low", "frame_high"),
        (Lean(-0.3, 1.0, forward=-0.04, head_tilt=0.08),),
    ),
)
