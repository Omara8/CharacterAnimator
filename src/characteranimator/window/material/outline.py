"""The outlined box of text fields and drop-down lists, with a label that floats up."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import (
    Follower,
    content_colour,
    mix,
    rounded,
    tint,
    type_font,
    words_width,
)
from characteranimator.window.material.scheme import Corner, Type

LABEL_ROOM = 8  # above the box, for the upper half of a floating label
LABEL_GAP = 4  # free room on both sides of a floating label
THIN, THICK = 1, 2


class Outline:
    """Paints the box and its label for one widget, and moves them smoothly."""

    def __init__(self, owner: QWidget, label: str = ""):
        self._owner = owner
        self._label = label
        self._focus = Follower(owner)
        self._lift = Follower(owner)

    @property
    def height(self) -> int:
        """Of the whole control: lower when there is no label to make room for."""
        return 48 + LABEL_ROOM if self._label else 40

    @property
    def label_width(self) -> int:
        return words_width(self._label, Type.BODY) if self._label else 0

    @property
    def label_is_away(self) -> bool:
        """Whether the place of the words is free."""
        return not self._label or self._lift.now == 1

    def box(self) -> QRectF:
        """The box inside the owner, whatever stands below it."""
        top = LABEL_ROOM if self._label else 0
        return QRectF(0, top, self._owner.width(), self.height - top)

    def paint(
        self, painter: QPainter, left: int, focused: bool, filled: bool, failed: bool = False
    ) -> None:
        """`left` is where the words begin. `filled` keeps the label out of their way."""
        focus = self._focus.follow(float(focused))
        lift = self._lift.be_at(1) if filled else self._lift.follow(float(focused))
        enabled = self._owner.isEnabled()
        painter.save()
        if self._label:
            self._paint_label(painter, left, lift, focus, failed)
        thickness = THIN + (THICK - THIN) * focus
        inset = thickness / 2
        path = rounded(self.box().adjusted(inset, inset, -inset, -inset), Corner.SMALL)
        painter.strokePath(path, QPen(self._line_colour(focus, failed, enabled), thickness))
        painter.restore()

    def _line_colour(self, focus: float, failed: bool, enabled: bool) -> QColor:
        if not enabled:
            return tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER)
        if failed:
            return QColor(scheme.ERROR)
        resting = scheme.ON_SURFACE if self._owner.underMouse() else scheme.OUTLINE
        return mix(QColor(resting), QColor(scheme.PRIMARY), focus)

    def _paint_label(
        self, painter: QPainter, left: int, lift: float, focus: float, failed: bool
    ) -> None:
        """Paint the label, then keep the line of the box away from it."""
        box = self.box()
        scale = 1 + (Type.BODY_SMALL.pixels / Type.BODY.pixels - 1) * lift
        middle = box.center().y() + (box.top() - box.center().y()) * lift
        enabled = self._owner.isEnabled()
        if failed and enabled:
            colour = QColor(scheme.ERROR)
        else:
            colour = content_colour(scheme.ON_SURFACE_VARIANT, enabled)
            colour = mix(colour, QColor(scheme.PRIMARY), focus)
        room = box.width() - 2 * left
        font = type_font(Type.BODY)
        painter.save()
        painter.translate(QPointF(left, middle))
        painter.scale(scale, scale)
        painter.setFont(font)
        painter.setPen(colour)
        words = painter.fontMetrics().elidedText(
            self._label, Qt.TextElideMode.ElideRight, int(room / scale)
        )
        width = painter.fontMetrics().horizontalAdvance(words)
        painter.drawText(QRectF(0, -12, width + 2, 24), Qt.AlignmentFlag.AlignVCenter, words)
        painter.restore()
        if lift:
            opening = (width * scale + 2 * LABEL_GAP) * lift
            centre = left + width * scale / 2
            around = QPainterPath()
            around.addRect(QRectF(self._owner.rect()))
            around.addRect(QRectF(centre - opening / 2, 0, opening, box.top() + THICK))
            painter.setClipPath(around)
