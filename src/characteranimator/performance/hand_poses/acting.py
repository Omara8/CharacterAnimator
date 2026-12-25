"""Hands doing something that can be seen without the thing being there."""

from characteranimator.performance.hand_pose import HandPose, bent, pointing

WIDE_ELBOW = (0.9, -0.5, -0.2)
HOLDING_A_PEN = (0.72, 0.6, 0.8, 0.9)

ACTING = {
    "please": HandPose(
        (0.098, -0.10, 0.28),
        (-0.2, 0.95, 0.25),
        (-1, -0.2, 0),
        bent(0.05),
        0.1,
        WIDE_ELBOW,
        touching=True,
    ),
    "clap_open": HandPose(
        (0.17, -0.18, 0.34), (-0.1, 0.5, 1), (-1, 0, 0), bent(0.1), touching=True
    ),
    "clap_shut": HandPose(
        (0.07, -0.18, 0.34), (-0.1, 0.5, 1), (-1, 0, 0), bent(0.1), touching=True
    ),
    "rub_near": HandPose((0.075, -0.22, 0.29), (-0.1, 0.4, 1), (-1, 0, 0), bent(0.1)),
    "rub_far": HandPose((0.075, -0.22, 0.36), (-0.1, 0.4, 1), (-1, 0, 0), bent(0.1)),
    "dust_high": HandPose((0.085, -0.13, 0.35), (-0.05, 0.3, 1), (-1, 0, 0), bent(0.1)),
    "dust_low": HandPose((0.085, -0.25, 0.35), (-0.05, 0.3, 1), (-1, 0, 0), bent(0.1)),
    "hug_over": HandPose(
        (-0.09, -0.06, 0.31),
        (-1, 0.35, -0.2),
        (0, 0, -1),
        bent(0.2),
        0.2,
        (1, -0.5, 0.35),
        touching=True,
    ),
    "hug_under": HandPose(
        (-0.03, -0.20, 0.21),
        (-1, 0.25, -0.05),
        (0, 0, -1),
        bent(0.2),
        0.2,
        (0.8, -0.8, -0.1),
        touching=True,
    ),
    "flex": HandPose(
        (0.42, 0.25, 0.06), (-0.2, 1, 0.05), (-1, -0.1, -0.1), bent(1.45), 0.9, (1, -0.2, 0)
    ),
    "drum_up": HandPose((0.16, -0.23, 0.36), (-0.1, 0.2, 1), (-0.2, -1, 0.1), pointing(), 0.9),
    "drum_down": HandPose((0.16, -0.31, 0.38), (-0.1, -0.35, 1), (-0.2, -1, -0.2), pointing(), 0.9),
    "raised_wide": HandPose((0.42, 0.17, 0.22), (0.5, 0.85, 0.2), (-0.1, 0.0, 1), bent(0.08), 0.0),
    "key_up": HandPose((0.13, -0.26, 0.37), (0, 0, 1), (0, -1, 0), bent(0.35)),
    "key_down": HandPose((0.13, -0.31, 0.37), (0, -0.1, 1), (0, -1, -0.1), bent(0.65)),
    "wheel_high": HandPose(
        (0.17, -0.07, 0.42), (-0.3, 0.7, 0.7), (-0.2, -0.7, 0.7), bent(1.4), 0.9
    ),
    "wheel_low": HandPose((0.17, -0.21, 0.42), (-0.3, 0.7, 0.7), (-0.2, -0.7, 0.7), bent(1.4), 0.9),
    "knock_back": HandPose((0.20, 0.0, 0.28), (0, 0.7, 0.7), (-0.4, -0.7, 0.6), bent(1.4), 0.9),
    "knock_there": HandPose((0.20, 0.0, 0.37), (0, 0.5, 0.85), (-0.4, -0.85, 0.5), bent(1.4), 0.9),
    "pad": HandPose((0.10, -0.27, 0.31), (-0.5, 0.1, 0.8), (0, 1, -0.1), bent(0.15)),
    "pen_start": HandPose(
        (0.03, -0.09, 0.35),
        (-0.5, -0.35, 0.8),
        (-0.4, -0.8, -0.4),
        HOLDING_A_PEN,
        0.6,
        (0.9, -0.2, -0.2),
    ),
    "pen_end": HandPose(
        (0.12, -0.09, 0.35),
        (-0.5, -0.35, 0.8),
        (-0.4, -0.8, -0.4),
        HOLDING_A_PEN,
        0.6,
        (0.9, -0.2, -0.2),
    ),
    "phone": HandPose((0.14, -0.16, 0.33), (-0.35, 0.7, 0.55), (-0.3, 0.45, -0.8), bent(0.45), 0.1),
    "phone_thumb": HandPose(
        (0.14, -0.16, 0.33), (-0.35, 0.7, 0.55), (-0.3, 0.45, -0.8), bent(0.45), 0.7
    ),
}
