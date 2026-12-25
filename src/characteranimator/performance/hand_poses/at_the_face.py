"""Hands at the head. These are measured from the eyes, so they fit heads of any size."""

from characteranimator.performance.hand_pose import ELBOW_LOW, HandPose, bent, pointing

HIGH_ELBOW = (1, -0.2, 0.1)
HOLDING_A_ZIP = (0.72, 0.45, 0.35, 0.3)

AT_THE_FACE = {
    "eye": HandPose(
        (0.135, -0.106, 0.165),
        (-0.42, 0.88, -0.16),
        (-0.75, -0.35, -0.5),
        pointing(),
        0.9,
        ELBOW_LOW,
        by_face=True,
    ),
    "chin": HandPose(
        (0.075, -0.235, 0.115),
        (-0.42, 0.88, 0.1),
        (-0.55, 0.0, -0.8),
        (0.55, 1.0, 1.15, 1.25),
        0.3,
        (0.35, -1.0, 0.1),
        by_face=True,
    ),
    "temple": HandPose(
        (0.165, -0.125, 0.045),
        (-0.45, 0.86, -0.24),
        (-0.75, -0.4, -0.1),
        pointing(),
        0.9,
        ELBOW_LOW,
        by_face=True,
    ),
    "ear": HandPose(
        (0.165, -0.13, 0.0),
        (-0.2, 0.97, -0.1),
        (-0.5, 0.0, 0.85),
        bent(0.3),
        0.3,
        ELBOW_LOW,
        by_face=True,
    ),
    "lips": HandPose(
        (0.085, -0.178, 0.165),
        (-0.42, 0.7, -0.55),
        (-0.4, -0.45, -0.8),
        (0.5, 0.55, 0.65, 0.8),
        0.5,
        ELBOW_LOW,
        by_face=True,
    ),
    "hat": HandPose(
        (0.19, -0.021, 0.105),
        (-0.30, 0.93, -0.05),
        (-0.9, -0.3, -0.2),
        bent(0.52),
        0.35,
        ELBOW_LOW,
        by_face=True,
    ),
    "palm_on_face": HandPose(
        (0.05, -0.13, 0.085), (-0.25, 0.95, -0.02), (0, 0, -1), bent(0.15), 0.1, ELBOW_LOW, True
    ),
    "over_mouth": HandPose(
        (0.125, -0.10, 0.085), (-1, 0.22, 0.05), (0, 0, -1), bent(0.1), 0.1, ELBOW_LOW, True
    ),
    "over_eye": HandPose(
        (0.065, -0.12, 0.085), (-0.15, 1, -0.03), (0, 0, -1), bent(0.1), 0.1, ELBOW_LOW, True
    ),
    "hush": HandPose(
        (0.03, -0.21, 0.08), (-0.05, 1, -0.02), (-1, 0, -0.2), pointing(), 0.9, ELBOW_LOW, True
    ),
    "shield": HandPose(
        (0.12, -0.17, 0.07), (-0.1, 1, 0.05), (-1, 0, -0.2), bent(0.05), 0.1, ELBOW_LOW, True
    ),
    "scratch_up": HandPose(
        (0.20, 0.03, -0.01), (-0.6, 0.75, -0.1), (-0.8, -0.6, 0), bent(0.6), 0.3, HIGH_ELBOW, True
    ),
    "scratch_down": HandPose(
        (0.20, 0.0, -0.01), (-0.6, 0.75, -0.1), (-0.8, -0.6, 0), bent(0.8), 0.3, HIGH_ELBOW, True
    ),
    "brow_start": HandPose(
        (0.02, 0.05, 0.10), (-1, 0.1, 0), (0, -0.3, 1), bent(0.3), 0.2, HIGH_ELBOW, True
    ),
    "brow_end": HandPose(
        (0.20, 0.05, 0.07), (-1, 0.2, 0.1), (0, -0.3, 1), bent(0.3), 0.2, HIGH_ELBOW, True
    ),
    "zip_start": HandPose(
        (0.02, -0.16, 0.14),
        (-0.4, 0.75, -0.3),
        (-0.5, -0.4, -0.7),
        HOLDING_A_ZIP,
        0.6,
        ELBOW_LOW,
        True,
    ),
    "zip_end": HandPose(
        (0.12, -0.15, 0.12),
        (-0.4, 0.75, -0.3),
        (-0.5, -0.4, -0.7),
        HOLDING_A_ZIP,
        0.6,
        ELBOW_LOW,
        True,
    ),
    "telephone": HandPose(
        (0.18, -0.12, 0.02),
        (-0.3, 0.6, 0.65),
        (-1, 0, -0.4),
        (1.4, 1.4, 1.4, 0.0),
        -0.25,
        ELBOW_LOW,
        True,
    ),
    "visor": HandPose(
        (0.17, 0.045, 0.08), (-1, 0.2, 0.1), (0, -1, 0.1), bent(0.05), 0.1, HIGH_ELBOW, True
    ),
    "salute": HandPose(
        (0.22, -0.02, 0.07),
        (-0.75, 0.6, -0.1),
        (-0.4, -0.7, 0.5),
        bent(0.05),
        0.2,
        HIGH_ELBOW,
        True,
    ),
    "head_side": HandPose(
        (0.16, -0.06, 0.02),
        (-0.25, 0.97, -0.05),
        (-1, -0.2, 0),
        bent(0.2),
        0.2,
        (0.9, -0.5, 0.1),
        True,
    ),
    "blown": HandPose(
        (0.34, 0.05, 0.10), (0.5, 0.85, 0.1), (-0.2, 0, 1), bent(-0.02), 0.0, ELBOW_LOW, True
    ),
    "cup": HandPose(
        (0.10, -0.15, 0.12), (-0.9, 0.2, 0.35), (-0.35, 0, -0.9), bent(0.8), 0.3, ELBOW_LOW, True
    ),
    "cup_up": HandPose(
        (0.10, -0.12, 0.12), (-0.9, 0.5, 0.3), (-0.35, -0.3, -0.9), bent(0.8), 0.3, ELBOW_LOW, True
    ),
}
