"""How a new puppet holds itself in the moods whose names the app knows.

A mood that is not here changes only the face.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Stance:
    """Movement values and hand shapes. Whatever a puppet does not have is left out."""

    movements: dict[str, float] = field(default_factory=dict)
    hands: dict[str, str] = field(default_factory=dict)


def _both_arms(shoulder: float, elbow: float) -> dict[str, float]:
    return {
        f"arm_{side}_{joint}": value
        for side in ("L", "R")
        for joint, value in (("shoulder", shoulder), ("elbow", elbow))
    }


def _both_hands(shape: str) -> dict[str, str]:
    return {"L": shape, "R": shape}


HAPPY = Stance({"head_y": -4, **_both_arms(22, 30)}, _both_hands("spread"))
SAD = Stance({"head_tilt": -4, "head_y": 5, **_both_arms(8, 22)})
SURPRISED = Stance({"head_y": -6, **_both_arms(12, 75)}, _both_hands("spread"))

STANCES = {
    "smug": Stance({"head_tilt": 5, "arm_L_shoulder": -8, "arm_L_elbow": 60}, {"L": "fist"}),
    "happy": HAPPY,
    "excited": HAPPY,
    "angry": Stance({"head_tilt": -3, "head_y": 3, **_both_arms(-4, 50)}, _both_hands("fist")),
    "cringe": Stance({"head_tilt": -6, **_both_arms(6, 55)}, _both_hands("flat")),
    "surprised": SURPRISED,
    "shocked": SURPRISED,
    "laugh": Stance(
        {"head_tilt": 4, "torso_lean": 1.5, "arm_L_shoulder": -10, "arm_L_elbow": 70},
        {"L": "flat"},
    ),
    "sad": SAD,
    "disappointed": SAD,
    "cunning": Stance({"head_tilt": 3, "arm_L_shoulder": -5, "arm_L_elbow": 55}, {"L": "point"}),
    "proud": Stance({"head_y": -5, "torso_lean": -1, **_both_arms(16, 8)}, _both_hands("fist")),
    "hopeful": Stance({"head_tilt": 3, "head_y": -4, **_both_arms(4, 65)}, _both_hands("flat")),
    "playful": Stance(
        {"head_tilt": 7, "torso_lean": 2, "arm_L_shoulder": 14, "arm_L_elbow": 40}, {"L": "point"}
    ),
    "tender": Stance({"head_tilt": 5, "head_y": 2, "arm_L_elbow": 55}, {"L": "flat"}),
    "serious": Stance({"head_y": 2, **_both_arms(2, 12)}),
    "confused": Stance({"head_tilt": -7, **_both_arms(14, 45)}, _both_hands("spread")),
    "skeptical": Stance({"head_tilt": 4, "head_x": 4, "torso_lean": 2, "arm_L_elbow": 62}),
    "suspicious": Stance({"head_tilt": -3, "head_y": 4, "torso_lean": -2, **_both_arms(-2, 35)}),
    "worried": Stance({"head_tilt": -3, "head_y": 4, **_both_arms(0, 60)}, _both_hands("fist")),
    "embarrassed": Stance({"head_tilt": -6, "head_y": 6, "head_x": -4, **_both_arms(-2, 25)}),
    "bored": Stance({"head_tilt": 7, "head_y": 4, "torso_lean": 1.5}),
    "tired": Stance({"head_tilt": -3, "head_y": 9, "torso_lean": -1}),
    "disgusted": Stance(
        {"head_tilt": 5, "head_x": 5, "torso_lean": 2, **_both_arms(8, 65)}, _both_hands("flat")
    ),
}
