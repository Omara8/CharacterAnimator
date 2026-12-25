"""Numbers, halves and one thing against another."""

from characteranimator.performance.move import (
    ARRIVE,
    WIND_UP,
    HandKey,
    Lean,
    Move,
    one_hand,
    two_hands,
)
from characteranimator.performance.vocabulary import Meaning
from characteranimator.performance.vocabulary import Meaning as M


def _counting(pose: str, fingers: str, meaning: Meaning) -> tuple[Move, ...]:
    """Three ways to say "number one": fingers up, marking its place, and tapped on the palm."""
    return (
        Move(
            fingers,
            f"Holds up {fingers}",
            (meaning,),
            one_hand(pose),
            (Lean(-0.3, 0.5, head_nod=0.05),),
        ),
        Move(
            f"{fingers}, over here",
            f"Holds up {fingers} while the other hand marks a place",
            (meaning,),
            two_hands("slice_low", pose),
            (Lean(-0.3, 0.6, forward=0.07, twist=0.08),),
        ),
        Move(
            f"{fingers}, off the palm",
            f"Taps the other palm, then holds up {fingers}",
            (meaning,),
            (HandKey(-0.6, "give", "point_down"), HandKey(-0.16, "give", pose)),
            (Lean(-0.5, 0.2, head_nod=0.06), Lean(-0.1, 0.5, forward=0.04)),
        ),
    )


COUNTING: tuple[Move, ...] = (
    Move(
        "slice and push away",
        "Slices something in two and pushes one part aside",
        (M.HALF,),
        (
            HandKey(-0.95, "hold_wide", "hold_wide"),
            HandKey(-0.5, "hold_wide", "slice_high"),
            HandKey(-0.16, "hold_wide", "slice_low"),
            HandKey(0.42, "hold_near", "push_aside"),
        ),
        (
            Lean(-0.2, 0.2, forward=0.10, sink=0.02, head_nod=0.06),
            Lean(0.45, 0.5, twist=-0.18, head_turn=-0.15),
        ),
    ),
    Move(
        "chop in two",
        "The edge of one hand chops into the other palm",
        (M.HALF, M.STRONG),
        (
            HandKey(-0.6, "offer", "slice_high"),
            HandKey(-0.18, "offer", "slice_low"),
            HandKey(0.4, "level_low", "slice_low"),
        ),
        (Lean(-0.2, 0.35, forward=0.09, sink=0.015, head_nod=0.07),),
    ),
    Move(
        "pull it apart",
        "Both hands pull something apart from the middle",
        (M.HALF, M.CONTRAST),
        (
            HandKey(WIND_UP, "hold_near", "hold_near"),
            HandKey(-0.12, "push_aside", "push_aside"),
        ),
        (Lean(-0.4, 0.2, forward=0.06), Lean(0.0, 0.5, forward=-0.03)),
    ),
    Move(
        "low to high",
        "One hand shows the low end, then the other the high end",
        (M.RANGE,),
        (HandKey(ARRIVE, left="level_low"), HandKey(-0.36, right="level_high", on_second=True)),
        (Lean(-0.3, 0.6, side=0.05, head_turn=0.12),),
        needs_second=True,
    ),
    Move(
        "raise the level",
        "One flat hand rises from low to high",
        (M.RANGE,),
        (HandKey(ARRIVE, right="level_low"), HandKey(-0.4, right="level_high", on_second=True)),
        (Lean(-0.3, 0.5, side=-0.04, sink=0.02),),
        needs_second=True,
    ),
    Move(
        "this side, that side",
        "Offers one thing on one hand, then another on the other",
        (M.RANGE,),
        (HandKey(ARRIVE, left="offer"), HandKey(-0.36, right="offer", on_second=True)),
        (Lean(-0.3, 0.7, hip=0.025, head_turn=0.12),),
        needs_second=True,
    ),
    Move(
        "stretch the gap",
        "Hands start together and move apart to show a span",
        (M.RANGE,),
        (
            HandKey(ARRIVE, "hold_near", "hold_near"),
            HandKey(-0.36, "hold_wide", "hold_wide", on_second=True),
        ),
        (Lean(-0.3, 0.6, forward=0.05),),
        needs_second=True,
    ),
    *_counting("one", "one finger", M.FIRST),
    *_counting("two", "two fingers", M.SECOND),
    *_counting("three", "three fingers", M.THIRD),
    Move(
        "next in line",
        "One hand marks a place and then the one beside it",
        (M.NEXT,),
        (HandKey(WIND_UP, right="slice_low"), HandKey(-0.12, right="slice_side")),
        (Lean(-0.2, 0.5, twist=-0.10, head_turn=-0.08, head_nod=0.04),),
    ),
)
