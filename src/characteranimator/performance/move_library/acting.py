"""Acting something out, as a storyteller does."""

from characteranimator.performance.move import (
    WIND_UP,
    HandKey,
    Lean,
    Move,
    held,
    one_hand,
    repeated,
)

ACTING: tuple[Move, ...] = (
    Move(
        "slow clap",
        "Claps slowly, three times",
        (),
        repeated(("clap_open", "clap_open"), ("clap_shut", "clap_shut"), every=0.36, times=3),
        (Lean(-0.3, 1.9, forward=-0.04, head_nod=0.06),),
    ),
    Move(
        "please",
        "Palms together in front of the chest: please",
        (),
        held("please", "please", until=0.6),
        (Lean(-0.3, 1.2, forward=0.10, head_tilt=0.10, shrug=0.15),),
    ),
    Move(
        "rub the hands",
        "Rubs both hands together, looking forward to it",
        (),
        repeated(("rub_near", "rub_far"), ("rub_far", "rub_near"), every=0.24, times=3),
        (Lean(-0.3, 1.4, forward=0.08, shrug=0.25),),
    ),
    Move(
        "dust off the hands",
        "Brushes one hand off the other: job done",
        (),
        repeated(("dust_high", "dust_low"), ("dust_low", "dust_high"), every=0.3, times=2),
        (Lean(-0.3, 1.2, head_nod=0.05, head_tilt=0.05),),
    ),
    Move(
        "hug",
        "Opens the arms, then wraps them around the chest",
        (),
        (
            HandKey(-0.95, "wide", "wide"),
            HandKey(-0.45, right="hug_under"),
            HandKey(0.0, left="hug_over"),
            HandKey(1.2, left="ready"),  # the arm on top lets go first
            HandKey(1.5, "rest", "rest"),
        ),
        (Lean(0.1, 1.2, head_tilt=0.12, shrug=0.25, forward=0.04),),
    ),
    Move(
        "flex an arm",
        "Raises one arm and shows the muscle",
        (),
        one_hand("flex"),
        (Lean(-0.3, 0.9, side=-0.03, head_turn=-0.25, twist=-0.06),),
    ),
    Move(
        "drumroll",
        "Two fingers drum on the table",
        (),
        repeated(("drum_up", "drum_down"), ("drum_down", "drum_up"), every=0.18, times=4),
        (Lean(-0.3, 1.3, forward=0.12, sink=0.02),),
    ),
    Move(
        "big reveal",
        "Both arms swing up and open: ta-da",
        (),
        (HandKey(WIND_UP, "hold_near", "hold_near"), HandKey(-0.12, "raised_wide", "raised_wide")),
        (Lean(-0.6, 0.3, forward=0.08, sink=0.025), Lean(-0.05, 0.9, forward=-0.08)),
    ),
    Move(
        "type on a keyboard",
        "Both hands type in the air",
        (),
        repeated(("key_up", "key_down"), ("key_down", "key_up"), every=0.18, times=4),
        (Lean(-0.3, 1.4, forward=0.09, head_nod=0.16),),
    ),
    Move(
        "drive a car",
        "Turns a steering wheel one way and back",
        (),
        repeated(("wheel_high", "wheel_low"), ("wheel_low", "wheel_high"), every=0.45, times=2),
        (Lean(-0.3, 0.4, side=-0.05), Lean(0.2, 0.4, side=0.05), Lean(0.65, 0.4, side=-0.04)),
    ),
    Move(
        "knock on the door",
        "One fist knocks three times",
        (),
        repeated((None, "knock_back"), (None, "knock_there"), every=0.2, times=3),
        (Lean(-0.3, 1.0, forward=0.06, head_turn=0.08),),
    ),
    Move(
        "write it down",
        "One hand writes on the palm of the other",
        (),
        repeated(("pad", "pen_start"), ("pad", "pen_end"), every=0.32, times=2),
        (Lean(-0.3, 1.3, head_nod=0.24, forward=0.07),),
    ),
    Move(
        "look at the phone",
        "Looks down at a phone and scrolls with the thumb",
        (),
        repeated((None, "phone"), (None, "phone_thumb"), every=0.35, times=2),
        (Lean(-0.3, 1.5, head_nod=0.30, forward=0.05),),
    ),
)
