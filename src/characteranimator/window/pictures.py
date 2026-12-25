"""Turns the pictures the app works with into the ones Qt shows."""

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


def image_of(picture: Image.Image) -> QImage:
    """`picture` has a see-through layer (RGBA)."""
    width, height = picture.size
    form = QImage.Format.Format_RGBA8888
    return QImage(picture.tobytes(), width, height, 4 * width, form).copy()


def scaled_to_height(image: QImage, height: int, ratio: float) -> QImage:
    """Sharp on a screen that shows `ratio` real pixels for each pixel of the window."""
    smooth = Qt.TransformationMode.SmoothTransformation
    result = image.scaledToHeight(round(height * ratio), smooth)
    result.setDevicePixelRatio(ratio)
    return result
