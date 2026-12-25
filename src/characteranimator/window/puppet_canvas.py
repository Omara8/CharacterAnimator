"""The drawn puppet with its joints on top. A joint can be picked, dragged and nudged."""

from collections.abc import Mapping
from dataclasses import dataclass

from PIL import Image
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, tint
from characteranimator.window.material.scheme import Corner
from characteranimator.window.material.state_layer import StateLayer
from characteranimator.window.pictures import image_of

RADIUS = 8
HALO = 16  # around the joint that is chosen or under the mouse
HALO_STRENGTH = 0.32
REACH = 16  # how near a click must be to a joint, in screen pixels
ARROWS = {
    Qt.Key.Key_Left: (-1, 0),
    Qt.Key.Key_Right: (1, 0),
    Qt.Key.Key_Up: (0, -1),
    Qt.Key.Key_Down: (0, 1),
}
BIG_STEP = 10  # pixels of the drawing for an arrow key with Shift

Point = tuple[float, float]


@dataclass(frozen=True)
class Joint:
    title: str
    place: Point  # in pixels of the drawing
    parent: str | None


class PuppetCanvas(QWidget):
    picked = Signal(str)
    grabbed = Signal()  # a drag or a move with the keys begins
    dragged = Signal(str, float, float)  # the joint and its new place in the drawing

    def __init__(self):
        super().__init__()
        self.setMinimumSize(320, 320)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Joints of the puppet")
        self.setAccessibleDescription("The arrow keys move the chosen joint")
        self._layer = StateLayer(self, scheme.ON_SURFACE)
        self._drawing: QPixmap | None = None
        self._joints: Mapping[str, Joint] = {}
        self._chosen = ""
        self._held = ""
        self._hovered = ""
        self._is_dragging = False
        self._pressed_at = QPointF()

    def show_puppet(self, drawing: Image.Image, joints: Mapping[str, Joint], chosen: str) -> None:
        self._drawing = QPixmap.fromImage(image_of(drawing))
        self._joints = joints
        self._chosen = chosen
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        area = QRectF(self.rect())
        painter.fillPath(rounded(area, Corner.MEDIUM), QColor(scheme.SURFACE_CONTAINER_LOW))
        if self._drawing:
            painter.drawPixmap(self._area(), self._drawing, QRectF(self._drawing.rect()))
            self._paint_joints(painter)
        ring = rounded(area.adjusted(1, 1, -1, -1), Corner.MEDIUM - 1)
        self._layer.paint_focus_ring(painter, ring)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        joint = self._joint_at(event.position())
        if joint and event.button() is Qt.MouseButton.LeftButton:
            self._held, self._is_dragging = joint, False
            self._pressed_at = event.position()
            self.picked.emit(joint)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._held:
            self._hover(self._joint_at(event.position()))
            return
        if not self._is_dragging:
            if (event.position() - self._pressed_at).manhattanLength() < 2:
                return
            self._is_dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.grabbed.emit()
        area = self._area()
        place = (event.position() - area.topLeft()) / self._zoom(area)
        self.dragged.emit(self._held, place.x(), place.y())

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        if self._held:
            self._hover(self._held)
        self._held = ""

    def leaveEvent(self, _event: QEvent) -> None:
        self._hover("")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() not in ARROWS or self._chosen not in self._joints:
            super().keyPressEvent(event)
            return
        if not event.isAutoRepeat():
            self.grabbed.emit()
        step = BIG_STEP if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
        across, down = ARROWS[event.key()]
        x, y = self._joints[self._chosen].place
        self.dragged.emit(self._chosen, x + across * step, y + down * step)

    def _hover(self, joint: str) -> None:
        self.setToolTip(self._joints[joint].title if joint else "")
        self.setCursor(Qt.CursorShape.OpenHandCursor if joint else Qt.CursorShape.ArrowCursor)
        if joint != self._hovered:
            self._hovered = joint
            self.update()

    def _paint_joints(self, painter: QPainter) -> None:
        for joint in self._joints.values():
            if joint.parent:
                start = self._on_screen(self._joints[joint.parent].place)
                painter.setPen(QPen(QColor(scheme.SURFACE), 4))
                painter.drawLine(start, self._on_screen(joint.place))
                painter.setPen(QPen(QColor(scheme.ON_SURFACE), 1.5))
                painter.drawLine(start, self._on_screen(joint.place))
        for name, joint in self._joints.items():
            is_chosen = name == self._chosen
            place = self._on_screen(joint.place)
            if is_chosen or name == self._hovered:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(tint(scheme.PRIMARY, HALO_STRENGTH))
                painter.drawEllipse(place, HALO, HALO)
            painter.setPen(QPen(QColor(scheme.ON_PRIMARY if is_chosen else scheme.SURFACE), 2.5))
            painter.setBrush(QColor(scheme.PRIMARY if is_chosen else scheme.ON_SURFACE))
            painter.drawEllipse(place, RADIUS, RADIUS)

    def _area(self) -> QRectF:
        """Where the drawing is on the widget: as large as fits, in the middle."""
        size = self._drawing.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        left, top = (self.width() - size.width()) / 2, (self.height() - size.height()) / 2
        return QRectF(left, top, size.width(), size.height())

    def _zoom(self, area: QRectF) -> float:
        return area.height() / self._drawing.height()

    def _on_screen(self, place: Point) -> QPointF:
        area = self._area()
        return area.topLeft() + QPointF(*place) * self._zoom(area)

    def _joint_at(self, position: QPointF) -> str:
        """The nearest joint within reach, or nothing."""
        away = {
            name: (self._on_screen(joint.place) - position).manhattanLength()
            for name, joint in self._joints.items()
        }
        nearest = min(away, key=away.get, default="")
        return nearest if nearest and away[nearest] <= REACH else ""
