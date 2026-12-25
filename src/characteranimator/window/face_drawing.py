"""Paints a simple face from the same numbers that work the character's own face."""

from collections.abc import Mapping

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import mix

# The face is drawn in a box from -1 to 1. `side` is +1 on the right of the picture, where the
# character's left is.
SIDES = {1: "Left", -1: "Right"}
GAIN = 1.5  # a small picture needs a clearer face than a large one
EYE_X, EYE_Y, EYE_WIDE, EYE_HIGH = 0.36, -0.10, 0.125, 0.17
BROW_Y, BROW_HALF = -0.44, 0.19
MOUTH_Y, MOUTH_HALF = 0.42, 0.30
LINE = 0.085
SKIN, INK, CHEEK = scheme.ON_PRIMARY_CONTAINER, scheme.ON_PRIMARY, scheme.PRIMARY

Face = Mapping[str, float]


def draw_face(
    painter: QPainter, area: QRectF, face: Face, strength: float = 1, tilt: float = 0
) -> None:
    """`face` maps shape names, as in `MOOD_FACES`, to amounts; `strength` 0 is a plain face.

    `tilt` leans the head to the left of the picture, in degrees.
    """
    size = min(area.width(), area.height()) / 2
    painter.save()
    painter.translate(area.center())
    painter.scale(size, size)
    painter.rotate(-tilt)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(SKIN))
    painter.drawEllipse(QPointF(), 0.98, 0.98)
    amounts = _Amounts(face, strength)
    for side in SIDES:
        _cheek(painter, amounts, side)
        _eye(painter, amounts, side)
        _brow(painter, amounts, side)
    _nose(painter, amounts)
    _mouth(painter, amounts)
    painter.restore()


def draw_open_face(painter: QPainter, area: QRectF) -> None:
    """No mood of its own: an empty ring with three dots, for whatever the words bring."""
    size = min(area.width(), area.height()) / 2
    painter.save()
    painter.translate(area.center())
    painter.scale(size, size)
    ring = QPen(QColor(SKIN), 0.06, Qt.PenStyle.CustomDashLine)
    ring.setDashPattern([3.4, 2.6])
    painter.setPen(ring)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QPointF(), 0.94, 0.94)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(SKIN))
    for place in (-0.36, 0, 0.36):
        painter.drawEllipse(QPointF(place, 0), 0.1, 0.1)
    painter.restore()


class _Amounts:
    """Finds a shape under its own name, or under the name that means both sides."""

    def __init__(self, face: Face, strength: float):
        self._face, self._strength = face, strength * GAIN

    def of(self, name: str, side: int = 0) -> float:
        names = (name,) if not side else (f"{name}{SIDES[side]}", f"{name}*", name)
        return min(sum(self._face.get(each, 0) for each in names) * self._strength, 1.2)


def _cheek(painter: QPainter, amounts: _Amounts, side: int) -> None:
    strength = max(amounts.of("cheekSquint", side), amounts.of("cheekPuff"))
    if strength <= 0:
        return
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(mix(QColor(SKIN), QColor(CHEEK), min(strength, 1)))
    painter.drawEllipse(QPointF(side * 0.62, 0.22), 0.17, 0.11 + 0.05 * strength)


def _eye(painter: QPainter, amounts: _Amounts, side: int) -> None:
    """An upright oval; the lids cut it off from above and below."""
    wide, squint = amounts.of("eyeWide", side), amounts.of("eyeSquint", side)
    shut = min(amounts.of("eyeBlink", side), 1.0)
    look_x = 0.07 * (amounts.of("eyeLookOut", side) - amounts.of("eyeLookIn", side))
    look_y = 0.07 * (amounts.of("eyeLookDown", side) - amounts.of("eyeLookUp", side))
    centre = QPointF(side * (EYE_X + look_x), EYE_Y + look_y)
    if shut > 0.85:
        line = QPainterPath(centre + QPointF(-EYE_WIDE, 0))
        line.quadTo(centre + QPointF(0, 0.09), centre + QPointF(EYE_WIDE, 0))
        painter.strokePath(line, _pen())
        return
    grown = 1 + 0.45 * wide
    eye = QPainterPath()
    eye.addEllipse(centre, EYE_WIDE * grown, EYE_HIGH * grown)
    top = EYE_HIGH * grown * (1 - 1.7 * shut - 0.45 * amounts.of("browDown", side))
    bottom = EYE_HIGH * grown * (1 - 0.95 * min(squint, 0.9))
    lids = QPainterPath()
    lids.addRect(QRectF(centre.x() - 0.4, centre.y() - top, 0.8, max(top + bottom, 0.06)))
    painter.fillPath(eye.intersected(lids), QColor(INK))


def _brow(painter: QPainter, amounts: _Amounts, side: int) -> None:
    down, outer = amounts.of("browDown", side), amounts.of("browOuterUp", side)
    inner = amounts.of("browInnerUp", side)
    middle = side * EYE_X
    inner_end = QPointF(middle - side * BROW_HALF, BROW_Y - 0.20 * inner + 0.20 * down)
    outer_end = QPointF(middle + side * BROW_HALF, BROW_Y - 0.17 * outer - 0.02 * down + 0.03)
    bend = QPointF(middle, (inner_end.y() + outer_end.y()) / 2 - 0.10 - 0.07 * outer + 0.10 * down)
    line = QPainterPath(inner_end)
    line.quadTo(bend, outer_end)
    painter.strokePath(line, _pen())


def _nose(painter: QPainter, amounts: _Amounts) -> None:
    """Only a wrinkled nose shows."""
    for side in SIDES:
        sneer = amounts.of("noseSneer", side)
        if sneer > 0.1:
            line = QPainterPath(QPointF(side * 0.07, -0.02 - 0.08 * sneer))
            line.lineTo(side * 0.15, 0.08)
            painter.strokePath(line, _pen(0.055))


def _mouth(painter: QPainter, amounts: _Amounts) -> None:
    narrow = max(amounts.of("mouthPucker"), amounts.of("mouthFunnel"))
    aside = 0.18 * (amounts.of("mouthLeft") - amounts.of("mouthRight"))
    corners = {side: _corner(amounts, side, narrow, aside) for side in SIDES}
    level = sum(corner.y() for corner in corners.values()) / 2
    pull = MOUTH_Y - level  # above 0 for a smile: the middle hangs below the corners
    lifted = 0.10 * amounts.of("mouthShrugLower") + 0.10 * _both(amounts, "mouthUpperUp")
    middle = QPointF(aside, MOUTH_Y + 0.9 * pull - lifted)
    funnel, lower = amounts.of("mouthFunnel"), _both(amounts, "mouthLowerDown")
    opened = max(amounts.of("jawOpen"), 0.4 * funnel, 0.3 * lower)
    mouth = QPainterPath(corners[-1])
    if opened < 0.05:
        mouth.quadTo(middle, corners[1])
        painter.strokePath(mouth, _pen())
        return
    mouth.quadTo(middle - QPointF(0, 0.10 * opened), corners[1])
    mouth.quadTo(middle + QPointF(0, 0.75 * opened), corners[-1])
    painter.fillPath(mouth, QColor(INK))
    painter.strokePath(mouth, _pen())


def _corner(amounts: _Amounts, side: int, narrow: float, aside: float) -> QPointF:
    smile, frown = amounts.of("mouthSmile", side), amounts.of("mouthFrown", side)
    stretch, press = amounts.of("mouthStretch", side), amounts.of("mouthPress", side)
    half = MOUTH_HALF * (1 + 0.30 * smile + 0.35 * stretch - 0.12 * press - 0.62 * narrow)
    dimple = 0.05 * amounts.of("mouthDimple", side)
    return QPointF(
        aside + side * half, MOUTH_Y - 0.20 * smile - dimple + 0.24 * frown + 0.04 * stretch
    )


def _both(amounts: _Amounts, name: str) -> float:
    return sum(amounts.of(name, side) for side in SIDES) / 2


def _pen(width: float = LINE) -> QPen:
    return QPen(
        QColor(INK),
        width,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
