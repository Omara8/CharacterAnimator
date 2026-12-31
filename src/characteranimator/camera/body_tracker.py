"""Finds the body and the hands in a picture with MediaPipe. Both models are given as files."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from characteranimator.camera.seen import (
    LEFT_ELBOW,
    LEFT_SHOULDER,
    LEFT_WRIST,
    RIGHT_ELBOW,
    RIGHT_SHOULDER,
    RIGHT_WRIST,
    BodySeen,
)

DIGITS = 4
TO_PERSON = np.array([1, -1, -1])  # MediaPipe counts down and away from the camera
SURE = 0.5
NEAR_WRIST = 0.12  # of the picture's height: a hand further away belongs to another wrist
SURE_HAND = 0.8  # of which hand it is, when no wrist tells
ARMS = {
    "left": (LEFT_SHOULDER, LEFT_ELBOW, LEFT_WRIST),
    "right": (RIGHT_SHOULDER, RIGHT_ELBOW, RIGHT_WRIST),
}
PALM = [0, 5, 9, 13, 17]  # points of a hand that keep their distances whatever the fingers do
LENS = 0.75  # how far away a thing is that fills the picture's longer side, in its own widths
BONE = 0.72  # of the shoulders' width: the upper arm, and the lower one
HANGING = np.array([0.35, -1.0, -0.25])  # where an elbow goes that is not seen, on the left


class BodyTracker:
    """MediaPipe must be importable already, which a `Tracker` sees to."""

    def __init__(self, body_model: Path, hand_model: Path):
        import mediapipe
        from mediapipe.tasks.python import BaseOptions, vision

        def options(kind: type, model: Path, **more: object) -> object:
            base = BaseOptions(model_asset_buffer=model.read_bytes())
            return kind(base_options=base, running_mode=vision.RunningMode.VIDEO, **more)

        self._mediapipe = mediapipe
        self._body = vision.PoseLandmarker.create_from_options(
            options(vision.PoseLandmarkerOptions, body_model)
        )
        self._hands = vision.HandLandmarker.create_from_options(
            options(vision.HandLandmarkerOptions, hand_model, num_hands=2)
        )
        self._beside = ThreadPoolExecutor(1)
        self._last_ms = -1

    def find(self, pixels: np.ndarray, at: float) -> BodySeen | None:
        """`pixels` are rows of red, green and blue. A hand in the picture leads its
        arm, also when the rest of that arm is not seen."""
        self._last_ms = max(self._last_ms + 1, int(at * 1000))
        image = self._mediapipe.Image(
            image_format=self._mediapipe.ImageFormat.SRGB, data=np.ascontiguousarray(pixels)
        )
        finding = self._beside.submit(self._hands.detect_for_video, image, self._last_ms)
        found = self._body.detect_for_video(image, self._last_ms)
        seen = finding.result()
        if not found.pose_world_landmarks:
            return None
        spots = _numbers(found.pose_landmarks[0])
        sure = _sureness(found.pose_landmarks[0], spots)
        height, width = pixels.shape[:2]
        points = _numbers(found.pose_world_landmarks[0]) * TO_PERSON
        hands = {}
        for side, (flat, solid) in hands_by_side(seen, spots, sure, width / height).items():
            hands[side] = _short(solid)
            size = np.array([width, height])
            lead_arm(side, flat * size, solid, spots[:, :2] * size, points, sure, size)
        return BodySeen(at, _short(points), _short(sure), hands)


def hands_by_side(
    seen: object, spots: np.ndarray, sure: np.ndarray, wide: float
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """The flat and the solid points of each hand of a HandLandmarkerResult. The wrist it is at
    says whose it is, or else its own looks. `wide` is the picture's width as a share of its
    height."""
    hands: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    shape = np.array([wide, 1])
    for spread, solid, looks in zip(
        seen.hand_landmarks, seen.hand_world_landmarks, seen.handedness, strict=True
    ):
        flat = _numbers(spread)[:, :2]
        away = {
            side: float(np.linalg.norm((spots[wrist, :2] - flat[0]) * shape))
            for side, (_, _, wrist) in ARMS.items()
            if sure[wrist] > SURE
        }
        side = min(away, key=away.get, default=None)
        if side is None or away[side] >= NEAR_WRIST:
            side = looks[0].category_name.lower() if looks[0].score > SURE_HAND else None
        if side in ARMS and side not in hands:
            hands[side] = flat, _numbers(solid) * TO_PERSON
    return hands


def lead_arm(
    side: str,
    flat: np.ndarray,
    solid: np.ndarray,
    spots: np.ndarray,
    points: np.ndarray,
    sure: np.ndarray,
    size: np.ndarray,
) -> None:
    """Puts the wrist in `points` where the hand is, and an elbow that is not seen where it can
    be. `flat` and `spots` are in pixels; how large the hand looks says how near it is."""
    shoulder, elbow, wrist = ARMS[side]
    has_shoulders = min(sure[LEFT_SHOULDER], sure[RIGHT_SHOULDER]) > SURE
    is_seen = min(sure[wrist], sure[elbow]) > SURE
    if is_seen or not has_shoulders:
        return
    scale = _spread(spots[[LEFT_SHOULDER, RIGHT_SHOULDER]]) / max(
        _spread(points[[LEFT_SHOULDER, RIGHT_SHOULDER], :2]), 0.05
    )
    near = _spread(flat[PALM]) / max(_spread(solid[PALM, :2]), 0.01)
    away = LENS * size.max()
    middle = size / 2
    x, y = (flat[0] - middle) / near - (spots[shoulder] - middle) / scale
    gap = np.array([x, -y, away / scale - away / near])
    bone = BONE * np.linalg.norm(points[LEFT_SHOULDER] - points[RIGHT_SHOULDER])
    far = np.linalg.norm(gap)
    gap *= min(1.0, 1.95 * bone / max(far, 1e-6))
    points[wrist] = points[shoulder] + gap
    sure[wrist] = 1.0
    if sure[elbow] < SURE:
        points[elbow] = points[shoulder] + gap / 2 + _sag(gap, bone, side)


def _sag(gap: np.ndarray, bone: float, side: str) -> np.ndarray:
    """From the middle of an arm to its elbow, which hangs down and out."""
    along = gap / max(np.linalg.norm(gap), 1e-6)
    way = HANGING * [1 if side == "left" else -1, 1, 1]
    way = way - along * (way @ along)
    length = np.sqrt(max(bone**2 - (np.linalg.norm(gap) / 2) ** 2, 0.0))
    return way / max(np.linalg.norm(way), 1e-6) * length


def _spread(points: np.ndarray) -> float:
    """How far the points are from their middle."""
    return float(np.linalg.norm(points - points.mean(axis=0)))


def _numbers(landmarks: list) -> np.ndarray:
    return np.array([(point.x, point.y, point.z) for point in landmarks], float)


def _sureness(landmarks: list, spots: np.ndarray) -> np.ndarray:
    """0 for what is outside the picture, which MediaPipe only guesses."""
    inside = ((spots[:, :2] >= 0) & (spots[:, :2] <= 1)).all(axis=1)
    return np.array([point.visibility for point in landmarks], float) * inside


def _short(numbers: np.ndarray) -> list:
    return np.round(numbers, DIGITS).tolist()
