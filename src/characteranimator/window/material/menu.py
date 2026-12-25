"""The Material 3 menu, and the rounded surface that every list that pops up stands on."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QColor, QPainter, QPaintEvent, QPen, QShowEvent
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Curve, Motion, Speed
from characteranimator.window.material.painting import content_colour, rounded, smooth_painter, tint
from characteranimator.window.material.pressable import draw_drawing, draw_words
from characteranimator.window.material.scheme import Corner, Type

LINE_HEIGHT = 40
PADDING = 8  # above the first and below the last line
SIDE = 16
ICON = 20
WORDS_LEFT = SIDE + ICON + 12
SEPARATOR = 9
SCROLL_STRIP = 16

# Only for Qt to know how much room a line takes; everything is painted here.
ROOM = f"""
QMenu {{
    background: transparent; border: 0; margin: 0; padding: {PADDING}px 0; menu-scrollable: 1;
}}
QMenu::item {{
    height: {LINE_HEIGHT}px; padding: 0 {SIDE}px 0 {WORDS_LEFT}px; margin: 0; border: 0;
    font-family: "{scheme.FONT}"; font-size: {Type.BODY.pixels}px; font-weight: 400;
}}
QMenu::separator {{ height: {SEPARATOR}px; margin: 0; }}
QMenu::scroller {{ height: {SCROLL_STRIP}px; }}
"""


def make_see_through(popup: QWidget) -> None:
    """No square behind the rounded corners: no frame, no shadow, no opaque background.

    Windows' own way of unfolding lists paints that square for a moment, so it is switched off.
    """
    popup.setWindowFlags(
        popup.windowFlags()
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.NoDropShadowWindowHint
    )
    popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    for effect in (
        Qt.UIEffect.UI_AnimateMenu,
        Qt.UIEffect.UI_FadeMenu,
        Qt.UIEffect.UI_AnimateCombo,
    ):
        QApplication.setEffectEnabled(effect, False)


def paint_surface(painter: QPainter, popup: QWidget) -> None:
    area = QRectF(popup.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
    path = rounded(area, Corner.SMALL)
    painter.fillPath(path, QColor(scheme.SURFACE_CONTAINER_HIGH))
    painter.strokePath(path, QPen(QColor(scheme.OUTLINE_VARIANT), 1))


@dataclass(frozen=True)
class _Look:
    drawing: Drawing | None = None
    danger: bool = False


class Menu(QMenu):
    """Actions that are needed now and then."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self._looks: dict[QAction, _Look] = {}
        self._shown = Motion(self, lambda _value: self.update(), Speed.QUICK, Curve.ENTER)
        self.setStyleSheet(ROOM)
        make_see_through(self)

    def add(
        self,
        words: str,
        drawing: Drawing | None,
        action: Callable[[], object],
        danger: bool = False,
    ) -> QAction:
        """One line. `danger` is for what cannot be taken back."""
        line = self.addAction(words.replace("&", "&&"))
        line.triggered.connect(lambda _checked: action())
        self._looks[line] = _Look(drawing, danger)
        return line

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._shown.jump_to(0)
        self._shown.glide_to(1)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.setOpacity(self._shown.now)
        paint_surface(painter, self)
        painter.setClipRect(self.rect().adjusted(1, PADDING, -1, -PADDING))
        for line in self.actions():
            area = QRectF(self.actionGeometry(line))
            if line.isSeparator():
                painter.setPen(QPen(QColor(scheme.OUTLINE_VARIANT), 1))
                middle = area.center().y()
                painter.drawLine(area.left(), middle, area.right(), middle)
            elif line.isVisible():
                self._paint_line(painter, line, area)

    def _paint_line(self, painter: QPainter, line: QAction, area: QRectF) -> None:
        look = self._looks.get(line, _Look())
        words = scheme.ERROR if look.danger else scheme.ON_SURFACE
        if line == self.activeAction() and line.isEnabled():
            painter.fillRect(area, tint(words, scheme.HOVER + scheme.PRESSED / 2))
        if look.drawing:
            colour = content_colour(
                scheme.ERROR if look.danger else scheme.ON_SURFACE_VARIANT, line.isEnabled()
            )
            place = QRectF(SIDE, area.center().y() - ICON / 2, ICON, ICON)
            draw_drawing(painter, place, look.drawing, colour)
        left = WORDS_LEFT if any(each.drawing for each in self._looks.values()) else SIDE
        colour = content_colour(words, line.isEnabled())
        draw_words(painter, area.adjusted(left, 0, 0, 0), line.text(), Type.BODY, colour)
