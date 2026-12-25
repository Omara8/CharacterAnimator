"""The small person that stands for the character in the app's own pictures."""

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath


def bust(area: QRectF) -> QPainterPath:
    """Head and shoulders. The shoulders end flat on the bottom of `area`."""
    height, middle = area.height(), area.center().x()
    head = 0.21 * height
    path = QPainterPath()
    path.addEllipse(QPointF(middle, area.top() + head), head, head)
    shoulders = QRectF(middle - 0.4 * height, area.top() + 0.5 * height, 0.8 * height, height)
    round_part = QPainterPath()
    round_part.addRoundedRect(shoulders, 0.3 * height, 0.3 * height)
    inside = QPainterPath()
    inside.addRect(area.adjusted(-height, 0, height, 0))
    return path.united(round_part.intersected(inside))


def body(area: QRectF) -> QPainterPath:
    """A whole person, from head to feet."""
    height, middle = area.height(), area.center().x()
    head = 0.09 * height
    path = QPainterPath()
    path.addEllipse(QPointF(middle, area.top() + head), head, head)
    for left, top, width, bottom in (
        (-0.14, 0.21, 0.28, 0.6),  # the trunk with its arms
        (-0.11, 0.45, 0.095, 1.0),  # one leg
        (0.015, 0.45, 0.095, 1.0),  # the other
    ):
        part = QRectF(
            middle + left * height,
            area.top() + top * height,
            width * height,
            (bottom - top) * height,
        )
        limb = QPainterPath()
        limb.addRoundedRect(part, 0.045 * height, 0.045 * height)
        path = path.united(limb)
    return path


def fill(painter: QPainter, shape: QPainterPath, colour: str, strength: float = 1) -> None:
    painter.save()
    painter.setOpacity(painter.opacity() * strength)
    painter.fillPath(shape, QColor(colour))
    painter.restore()
