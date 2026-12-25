"""What every control that can be pressed is built on: its behaviour and how it paints."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QHideEvent,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPixmapCache,
    QShowEvent,
)
from PySide6.QtWidgets import QPushButton

from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion
from characteranimator.window.material.painting import (
    content_colour,
    mix,
    rounded,
    smooth_painter,
    tint,
    type_font,
    words_width,
)
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.state_layer import StateLayer


def pill(area: QRectF) -> QPainterPath:
    return rounded(area, area.height() / 2)


def draw_words(
    painter: QPainter,
    area: QRectF,
    words: str,
    kind: Type,
    colour: QColor,
    align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft,
) -> None:
    """One line of text, in the middle of the height; it ends in dots when there is no room."""
    font = type_font(kind)
    if words_width(words, kind) > area.width() + 1:
        words = QFontMetrics(font).elidedText(
            words, Qt.TextElideMode.ElideRight, int(area.width()), Qt.TextFlag.TextShowMnemonic
        )
    painter.setFont(font)
    painter.setPen(colour)
    place = align | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextHideMnemonic
    painter.drawText(area, place, words)


def draw_drawing(painter: QPainter, area: QRectF, drawing: Drawing, colour: QColor) -> None:
    size = round(area.width())
    key = f"{drawing.name} {colour.name()} {size}"
    image = QPixmapCache.find(key)
    if image is None:
        image = picture(drawing, colour.name(), size)
        QPixmapCache.insert(key, image)
    painter.save()
    painter.setOpacity(painter.opacity() * colour.alphaF())
    painter.drawPixmap(area.topLeft(), image)
    painter.restore()


class Pressable(QPushButton):
    """A button that paints itself. Subclasses say how large it is and what it looks like."""

    def __init__(self, words: str, layer_colour: str):
        super().__init__(words)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._layer = StateLayer(self, layer_colour)
        self._chosen = Motion(self, lambda _: self.update())
        self.toggled.connect(self._show_chosen)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            super().keyPressEvent(event)
        elif not event.isAutoRepeat():
            self.click()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._keep_height()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._chosen.jump_to(self.isChecked())

    def _keep_height(self) -> None:
        """A crowded screen, or a style sheet, must not squeeze it."""
        self.setFixedHeight(self.sizeHint().height())

    def _show_chosen(self, chosen: bool) -> None:
        if self.isVisible():
            self._chosen.glide_to(chosen)
        else:
            self._chosen.jump_to(chosen)

    def _painter(self) -> QPainter:
        painter = smooth_painter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        return painter

    def _content_colour(self, resting: str, chosen: str) -> QColor:
        colour = mix(QColor(resting), QColor(chosen), self._chosen.now)
        return content_colour(colour.name(), self.isEnabled())

    def _chosen_colour(self) -> QColor:
        """The filling of a chosen control, as far as it has faded in."""
        if not self.isEnabled():
            return tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER * self._chosen.now)
        return tint(scheme.SECONDARY_CONTAINER, self._chosen.now)
