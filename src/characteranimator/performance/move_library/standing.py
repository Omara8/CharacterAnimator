"""Ways to stand and keep still while talking."""

from characteranimator.performance.move import HandKey, Lean, Move, held

STANDING: tuple[Move, ...] = (
    Move(
        "arms crossed",
        "Folds both arms in front of the chest and holds them",
        (),
        (
            # The arm on top goes round the outside of the other one, and is the first to let go.
            HandKey(-0.75, "hold_wide", "fold_under"),
            HandKey(-0.2, left="fold_over"),
            HandKey(1.6, left="hold_wide"),
            HandKey(1.9, "rest", "rest"),
        ),
        (Lean(-0.3, 1.9, forward=-0.05, head_tilt=0.04),),
    ),
    Move(
        "hands on hips",
        "Both hands on the hips, elbows out",
        (),
        held("hip", "hip"),
        (Lean(-0.3, 1.9, forward=-0.04),),
    ),
    Move(
        "hands behind the back",
        "Both hands behind the back, like a guide",
        (),
        (*held("behind_back", "behind_back"), HandKey(1.8, "rest", "rest")),
        (Lean(-0.2, 1.8, forward=-0.04, head_nod=-0.03),),
    ),
    Move(
        "fingertips together",
        "Brings the fingertips together and waits, thinking",
        (),
        held("steeple", "steeple"),
        (Lean(-0.3, 1.9, head_nod=0.05, head_tilt=0.05),),
    ),
)
