"""Choose where the character stands: a small screen with a round button in each corner."""

from PySide6.QtCore import QRectF, Signal
from PySide6.QtGui import QColor, QPaintEvent, QPen
from PySide6.QtWidgets import QButtonGroup, QWidget

from characteranimator.window.figure import bust, fill
from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.painting import rounded, smooth_painter, tint
from characteranimator.window.material.radio import RadioButton
from characteranimator.window.material.scheme import Corner
from characteranimator.window.widgets import column

PLACES = {  # which way from the middle: (across, down)
    "top left": (-1, -1),
    "top right": (1, -1),
    "bottom left": (-1, 1),
    "bottom right": (1, 1),
}
WHOLE_PICTURE = "none"
WIDTH, HEIGHT = 320, 180
EDGE = 6
BUTTON = 40
FIGURE = 0.4  # of the screen's height, as in the video
LARGE_FIGURE = 0.8


class CornerPicker(QWidget):
    """Only one place can be chosen at a time."""

    picked = Signal(str)

    def __init__(self):
        super().__init__()
        group = QButtonGroup(self)
        self._screen = _Screen()
        self._boxes = {place: RadioButton() for place in PLACES}
        for place, box in self._boxes.items():
            box.setToolTip(place.capitalize())
            box.setAccessibleName(place.capitalize())
            box.setParent(self._screen)
            box.setGeometry(_button_area(place).toRect())
        self._boxes[WHOLE_PICTURE] = RadioButton("Use the whole picture instead")
        for place, box in self._boxes.items():
            group.addButton(box)
            box.clicked.connect(lambda _checked, place=place: self.picked.emit(place))
        self.setLayout(column(self._screen, self._boxes[WHOLE_PICTURE], gap=4))

    def choose(self, place: str) -> None:
        self._boxes[place].setChecked(True)
        self._screen.stand_at(place)


class _Screen(QWidget):
    """The video in small. The figure walks to where the character will stand."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(WIDTH, HEIGHT)
        self._from = self._to = _figure_area(WHOLE_PICTURE)
        self._way = Motion(self, lambda _part: self.update(), Speed.MEDIUM, start=1)

    def stand_at(self, place: str) -> None:
        goal = _figure_area(place)
        if goal == self._to:
            return
        self._from, self._to = self._now(), goal
        self._way.jump_to(0)
        if self.isVisible():
            self._way.glide_to(1)
        else:
            self._way.jump_to(1)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        screen = rounded(QRectF(self.rect()).adjusted(1, 1, -1, -1), Corner.MEDIUM)
        painter.fillPath(screen, QColor(scheme.SURFACE_CONTAINER_HIGHEST))
        painter.setClipPath(screen)
        figure = self._now()
        painter.fillPath(rounded(figure, Corner.SMALL), tint(scheme.PRIMARY, scheme.HOVER))
        fill(painter, bust(figure.adjusted(0, 6, 0, 0)), scheme.PRIMARY)
        painter.setClipping(False)
        painter.strokePath(screen, QPen(QColor(scheme.OUTLINE_VARIANT), 2))

    def _now(self) -> QRectF:
        """Between where it came from and where it goes."""
        start, goal, part = self._from, self._to, self._way.now
        ends = zip(start.getRect(), goal.getRect(), strict=True)
        return QRectF(*(a + (b - a) * part for a, b in ends))


def _button_area(place: str) -> QRectF:
    across, down = PLACES[place]
    left = EDGE if across < 0 else WIDTH - EDGE - BUTTON
    top = EDGE if down < 0 else HEIGHT - EDGE - BUTTON
    return QRectF(left, top, BUTTON, BUTTON)


def _figure_area(place: str) -> QRectF:
    """Beside the button of its corner, or large in the middle of the whole picture."""
    if place not in PLACES:
        size = LARGE_FIGURE * HEIGHT
        return QRectF((WIDTH - size) / 2, HEIGHT - size, size, size)
    across, down = PLACES[place]
    size = FIGURE * HEIGHT
    beside = EDGE + BUTTON + 2
    left = beside if across < 0 else WIDTH - beside - size
    top = EDGE if down < 0 else HEIGHT - EDGE - size
    return QRectF(left, top, size, size)
