"""Hands at rest on or around the body, to hold while talking."""

from characteranimator.performance.hand_pose import HandPose, bent

STANDING = {
    # Folded arms: one forearm lies in front of the other, each hand at the other elbow.
    "fold_over": HandPose(
        (-0.10, -0.18, 0.31),
        (-1, 0.05, -0.15),
        (0, -0.4, -1),
        bent(0.25),
        0.2,
        (1, -0.55, 0.35),
        touching=True,
    ),
    "fold_under": HandPose(
        (-0.045, -0.28, 0.22),
        (-1, 0.05, -0.05),
        (0, -0.2, -1),
        bent(0.25),
        0.2,
        (0.8, -0.8, -0.05),
        touching=True,
    ),
    "hip": HandPose(
        (0.215, -0.45, 0.05),
        (-0.25, -0.5, 0.8),
        (-0.9, 0.1, -0.35),
        bent(0.5),
        0.0,
        (1, 0, -0.35),
        touching=True,
    ),
    "behind_back": HandPose(
        (0.125, -0.42, -0.25),
        (-0.5, -0.8, -0.35),
        (0, 0.3, -1),
        bent(0.4),
        0.3,
        (0.8, 0, -0.8),
        touching=True,
    ),
    "steeple": HandPose(
        (0.10, -0.19, 0.33),
        (-0.2, 0.75, 0.55),
        (-1, -0.2, 0),
        bent(0.1),
        0.1,
        (0.9, -0.5, -0.2),
        touching=True,
    ),
}
