"""Paints a picture with round corners."""

from PySide6.QtCore import QRectF
from PySide6.QtGui import QBrush, QImage, QPainter, QTransform

from characteranimator.window.material.painting import rounded

OVERHANG = 1  # a brush repeats its picture, so at its very edge the opposite one shines through


def paint_rounded(painter: QPainter, area: QRectF, image: QImage, corner: float) -> None:
    """Fill `area` with the middle of the picture, as large as fits without stretching it."""
    width, height = area.width() + 2 * OVERHANG, area.height() + 2 * OVERHANG
    scale = max(width / image.width(), height / image.height())
    left = area.center().x() - image.width() * scale / 2
    top = area.center().y() - image.height() * scale / 2
    brush = QBrush(image)
    brush.setTransform(QTransform.fromTranslate(left, top).scale(scale, scale))
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.fillPath(rounded(area, corner), brush)
