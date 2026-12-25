"""Finds the face in a picture with MediaPipe: its ARKit shapes, and how the head is held."""

import math
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import numpy as np

from characteranimator.camera.pictures import turned
from characteranimator.camera.seen import FaceSeen

# MediaPipe imports these for things that are not used here, and they are not installed.
UNUSED_MODULES = ("cv2", "sounddevice", "matplotlib", "matplotlib.pyplot")
NEUTRAL = "_neutral"  # MediaPipe's own extra shape
DIGITS = 4
SEARCH_AFTER_S = 1.0  # without a face
SIDEWAYS = math.radians(60)  # nobody holds the head like this, so the camera is on its side
SIDEWAYS_FOR_S = 0.5
QUARTER = math.pi / 2


class Tracker:
    """Slow to make: it loads MediaPipe and its model."""

    def __init__(self, helper: Path, model: Path):
        _make_importable(helper)
        import mediapipe
        from mediapipe.tasks.python import BaseOptions, vision

        self._mediapipe = mediapipe
        # The contents are given, because MediaPipe cannot open every path.
        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=model.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)
        self._last_ms = -1

    def find(self, pixels: np.ndarray, at: float) -> FaceSeen | None:
        """`pixels` are rows of red, green and blue. `at` must not go back between calls."""
        self._last_ms = max(self._last_ms + 1, int(at * 1000))
        image = self._mediapipe.Image(
            image_format=self._mediapipe.ImageFormat.SRGB, data=np.ascontiguousarray(pixels)
        )
        return face_seen(self._landmarker.detect_for_video(image, self._last_ms), at)


def _make_importable(helper: Path) -> None:
    for name in UNUSED_MODULES:
        sys.modules.setdefault(name, ModuleType(name))
    sys.modules["matplotlib"].pyplot = sys.modules["matplotlib.pyplot"]
    if str(helper) not in sys.path:
        sys.path.append(str(helper))  # last, so that the app's own packages come first


def face_seen(result: object, at: float) -> FaceSeen | None:
    """`result` is MediaPipe's FaceLandmarkerResult. Its Left and Right are the person's own."""
    if not result.face_blendshapes or not result.facial_transformation_matrixes:
        return None
    shapes = {
        shape.category_name: round(float(shape.score), DIGITS)
        for shape in result.face_blendshapes[0]
        if shape.category_name != NEUTRAL
    }
    return FaceSeen(at, shapes, *head_angles(result.facial_transformation_matrixes[0]))


def head_angles(matrix: np.ndarray) -> tuple[float, float, float]:
    """Turn, nod and tilt, in radians and with the signs of FaceSeen.

    The matrix places a face that looks at the camera: x is to the right in the picture, y up and
    z towards the camera. It is read as a tilt about z, then a nod about x, then a turn about y.
    """
    axes = np.asarray(matrix, float)[:3, :3]
    across, up, ahead = (axes / np.linalg.norm(axes, axis=0)).T
    turn = math.atan2(ahead[0], ahead[2])
    nod = math.atan2(-ahead[1], math.hypot(ahead[0], ahead[2]))
    tilt = math.atan2(-across[1], up[1])
    return turn, nod, tilt


class Upright:
    """Finds the face however the camera stands, and remembers how that was."""

    def __init__(self, find: Callable[[np.ndarray, float], FaceSeen | None]):
        self._find = find
        self._trying = 0
        self._missing_since: float | None = None
        self._sideways_since: float | None = None
        self.quarters = 0  # to the left, which made the last good face stand upright
        self.is_searching = False

    def look(self, pixels: np.ndarray, at: float) -> FaceSeen | None:
        face = self._find(turned(pixels, self._trying), at)
        if face is None:
            self._miss(at)
            return None
        self._missing_since, self.is_searching = None, False
        if abs(face.tilt) > SIDEWAYS:
            self._correct(face)
            return None
        self._sideways_since = None
        self.quarters = self._trying
        return face

    def _miss(self, at: float) -> None:
        """After a while every next picture is turned another way."""
        self._sideways_since = None
        if self._missing_since is None:
            self._missing_since = at
        self.is_searching = at - self._missing_since >= SEARCH_AFTER_S
        if self.is_searching:
            self._trying = (self._trying + 1) % 4

    def _correct(self, face: FaceSeen) -> None:
        """MediaPipe can also find a face that lies on its side or stands on its head."""
        if self._sideways_since is None:
            self._sideways_since = face.at
        if face.at - self._sideways_since >= SIDEWAYS_FOR_S:
            self._trying = (self._trying + round(face.tilt / QUARTER)) % 4
            self._sideways_since = None
