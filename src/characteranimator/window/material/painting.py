"""Small helpers for controls that paint themselves."""

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Curve, Motion, Speed
from characteranimator.window.material.scheme import Type


def tint(colour: str, strength: float) -> QColor:
    """A colour that lets the background through: 0 is invisible, 1 is solid."""
    result = QColor(colour)
    result.setAlphaF(strength)
    return result


def css(colour: str, strength: float) -> str:
    """The same as `tint`, in the words of a style sheet."""
    red, green, blue, _solid = QColor(colour).getRgb()
    return f"rgba({red}, {green}, {blue}, {strength})"


def content_colour(colour: str, enabled: bool) -> QColor:
    """The colour of words and drawings, faded when the control cannot be used."""
    return QColor(colour) if enabled else tint(scheme.ON_SURFACE, scheme.DISABLED_CONTENT)


def mix(first: QColor, second: QColor, share: float) -> QColor:
    """From the first colour (share 0) to the second one (share 1), see-through ones as well."""
    ends = zip(first.getRgbF(), second.getRgbF(), strict=True)
    return QColor.fromRgbF(*(a + (b - a) * share for a, b in ends))


def type_font(size: Type) -> QFont:
    font = QFont(scheme.FONT)
    font.setPixelSize(size.pixels)
    font.setWeight(QFont.Weight(size.weight))
    return font


def words_width(words: str, size: Type) -> int:
    """How much room one line of words takes."""
    hidden = Qt.TextFlag.TextHideMnemonic
    return QFontMetrics(type_font(size)).size(hidden, words).width() + 1


def rounded(area: QRectF, corner: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(area, corner, corner)
    return path


def smooth_painter(widget: QWidget) -> QPainter:
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    return painter


class Follower(Motion):
    """Glides after a state its owner reads while painting, so it is right however it changed."""

    def __init__(self, owner: QWidget, speed: Speed = Speed.SHORT, curve: Curve = Curve.STANDARD):
        super().__init__(owner, lambda _value: owner.update(), speed, curve)
        self._goal: float | None = None
        owner.installEventFilter(self)

    def follow(self, goal: float) -> float:
        """Where the movement is now, on its way to `goal`. The first time it is there at once."""
        if goal != self._goal:
            move = self.jump_to if self._goal is None else self.glide_to
            self._goal = goal
            move(goal)
        return self.now

    def be_at(self, goal: float) -> float:
        """Be at `goal` at once, for a state that must not be seen half-way."""
        if goal != self._goal or goal != self.now:
            self._goal = goal
            self.jump_to(goal)
        return self.now

    def eventFilter(self, _owner: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Hide:
            self.stop()
            self._goal = None
        return False
