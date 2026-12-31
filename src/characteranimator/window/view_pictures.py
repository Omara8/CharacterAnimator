"""Drawings of what the camera shows of a character, and of where it stands."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from characteranimator.config import ViewSettings
from characteranimator.window.figure import body, bust, fill
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, smooth_painter, tint
from characteranimator.window.material.scheme import Corner

BODY_HEIGHT = 104
PLAN_WIDTH, PLAN_HEIGHT = 240, 150
PERSON_FROM_TOP = 34
HEAD, SHOULDERS = 9, 21  # half the size, seen from above
REACH = 92  # from the character to the camera when nothing is enlarged
LOOK_LONG = 50  # how far its look is drawn when it is not into the camera
# For each body its drawing, and where that starts and ends, as shares of the picture's height.
BODY_DRAWINGS = {
    "full": (body, 0.08, 0.94),
    "torso": (bust, 0.12, 1.0),
    "shoulders": (bust, 0.12, 1.5),
}
CAMERA_LONG, CAMERA_WIDE, CAMERA_LENS = 20, 15, 7


class BodyPicture(QWidget):
    """A person, as much of it as one of the `body` settings shows."""

    def __init__(self, shown: str):
        super().__init__()
        self._draw, self._top, self._bottom = BODY_DRAWINGS[shown]
        self.setFixedHeight(BODY_HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        if not self.isEnabled():
            painter.setOpacity(scheme.DISABLED_CONTENT)
        area = QRectF(self.rect())
        painter.setClipPath(rounded(area, Corner.SMALL))
        painter.fillRect(area, QColor(scheme.SURFACE_CONTAINER_LOWEST))
        height = area.height()
        person = QRectF(
            area.center().x() - height / 2,
            self._top * height,
            height,
            (self._bottom - self._top) * height,
        )
        fill(painter, self._draw(person), scheme.PRIMARY)


class CameraPlan(QWidget):
    """The character from above, looking down the picture, with the camera and where it looks."""

    def __init__(self):
        super().__init__()
        self._view = ViewSettings()
        self.setFixedSize(PLAN_WIDTH, PLAN_HEIGHT)
        self.setAccessibleName("The camera seen from above")

    def show_view(self, view: ViewSettings) -> None:
        self._view = view
        self.update()

    @property
    def camera_place(self) -> QPointF:
        return PlanDrawing(self._view).camera

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.setClipPath(rounded(QRectF(self.rect()), Corner.MEDIUM))
        painter.fillRect(self.rect(), QColor(scheme.SURFACE_CONTAINER_LOWEST))
        PlanDrawing(self._view).paint(painter)


class PlanDrawing:
    """Draws the plan from the top left corner on, PLAN_WIDTH wide and PLAN_HEIGHT high."""

    def __init__(self, view: ViewSettings):
        self._view = view
        self._person = QPointF(PLAN_WIDTH / 2, PERSON_FROM_TOP)
        self.camera = self._place(view.bearing, REACH / math.sqrt(view.camera_zoom))

    def paint(self, painter: QPainter) -> None:
        is_from_side = self._view.looks_at == "screen"
        ahead = self._place(0, LOOK_LONG)
        self._paint_field(painter)
        painter.setPen(QPen(QColor(scheme.PRIMARY), 2, Qt.PenStyle.DashLine))
        painter.drawLine(self._person, ahead if is_from_side else self.camera)
        painter.setPen(Qt.PenStyle.NoPen)
        self._paint_person(painter, 0 if is_from_side else self._view.bearing)
        self._paint_camera(painter)

    def _place(self, angle: float, away: float) -> QPointF:
        """The character looks towards the viewer, so its own left is at the right."""
        turned = math.radians(angle)
        return self._person + QPointF(math.sin(turned), math.cos(turned)) * away

    def _paint_field(self, painter: QPainter) -> None:
        """What the camera sees: from its lens to both sides of the character."""
        turned = math.radians(self._view.bearing)
        beside = QPointF(math.cos(turned), -math.sin(turned)) * (SHOULDERS + 10)
        field = QPainterPath(self.camera)
        field.lineTo(self._person + beside)
        field.lineTo(self._person - beside)
        field.closeSubpath()
        painter.fillPath(field, tint(scheme.PRIMARY, 0.14))

    def _paint_person(self, painter: QPainter, faces: float) -> None:
        painter.save()
        painter.translate(self._person)
        painter.setBrush(QColor(scheme.PRIMARY_CONTAINER))
        painter.drawEllipse(QPointF(0, 0), SHOULDERS, HEAD)
        painter.rotate(-faces)
        painter.setBrush(QColor(scheme.PRIMARY))
        painter.drawEllipse(QPointF(0, HEAD), 3, 4)  # the nose
        painter.drawEllipse(QPointF(0, 0), HEAD, HEAD)
        painter.restore()

    def _paint_camera(self, painter: QPainter) -> None:
        painter.save()
        painter.translate(self.camera)
        painter.rotate(-self._view.bearing)
        colour = QColor(scheme.ON_SURFACE)
        case = QRectF(-CAMERA_WIDE / 2, 0, CAMERA_WIDE, CAMERA_LONG)
        painter.fillPath(rounded(case, 3), colour)
        lens = QRectF(-CAMERA_LENS / 2, -5, CAMERA_LENS, 6)
        painter.fillPath(rounded(lens, 1), colour)
        painter.restore()
