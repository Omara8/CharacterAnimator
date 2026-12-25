"""Hands that make a sign everybody knows."""

from characteranimator.performance.hand_pose import HandPose, bent, pointing

UPRIGHT = (-0.05, 1, 0.18)
TWO_BENT = (0.95, 0.95, 1.35, 1.4)
HIGH_ELBOW = (1, 0.1, 0)

SIGNS = {
    "ring": HandPose((0.23, 0.0, 0.31), UPRIGHT, (-0.3, 0, 1), (1.0, 0.12, 0.06, 0.02), 0.65),
    "thumb_down": HandPose(
        (0.22, -0.12, 0.36),
        (-0.8, -0.2, 0.6),
        (0.6, -0.55, 0.55),
        bent(1.45),
        -0.25,
        HIGH_ELBOW,
    ),
    "quote": HandPose((0.21, 0.05, 0.30), UPRIGHT, (-0.3, 0, 1), (0, 0, 1.35, 1.4), 0.9),
    "quote_bent": HandPose((0.21, 0.05, 0.30), UPRIGHT, (-0.3, 0, 1), TWO_BENT, 0.9),
    "wristwatch": HandPose(
        (0.06, -0.12, 0.30), (-1, -0.05, 0.05), (0, -1, -0.3), bent(0.5), 0.2, (0.9, -0.5, 0)
    ),
    "point_up": HandPose((0.27, 0.16, 0.20), (0, 1, 0.05), (-0.5, 0, 1), pointing(), 0.9),
    "come": HandPose((0.20, -0.12, 0.40), (0, 0.5, 1), (0, 1, -0.3), bent(0.1)),
    "come_bent": HandPose((0.20, -0.12, 0.38), (0, 0.7, 0.9), (0, 1, -0.5), bent(1.0)),
    "tilt_in": HandPose((0.24, -0.12, 0.38), (-0.1, 0.1, 1), (-0.5, -1, 0), bent(0.05)),
    "tilt_out": HandPose((0.24, -0.12, 0.38), (-0.1, 0.1, 1), (0.4, -1, 0), bent(0.05)),
    "frame_low": HandPose((0.14, 0.05, 0.40), (0, 1, 0.1), (-0.1, 0, 1), pointing(), -0.25),
    "frame_high": HandPose(
        (0.15, 0.24, 0.38), (-1, 0, 0.1), (0, 0, 1), pointing(), -0.25, HIGH_ELBOW
    ),
}
