"""The slim, see-through list of hotkeys at the side of the screen. Nobody can click or type in it.

It paints itself, so that it looks the same in the app and in a process without the app's look.
"""

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QPainter,
    QPaintEvent,
)
from PySide6.QtWidgets import QWidget

from characteranimator.app.hotkey_settings import ReminderSettings
from characteranimator.app.hotkeys import Reminder

SHARE = 1 / 8  # of the screen's width
NARROWEST, WIDEST = 168, 320
FROM_EDGE = 14
FONT = "Segoe UI"
GROUND, WORDS, HEADING, SHADOW = "#121318", "#ffffff", "#c9d0ff", "#000000"
SOLID = {"little": 0.82, "medium": 0.6, "very": 0.36}  # how solid the ground is
NOTHING_SET = "No hotkeys are set"
# Windows 10 version 2004 is the first that leaves a window out of recordings. Older ones would
# show a black box there.
LEAVE_OUT, FIRST_BUILD = 0x11, 19041


@dataclass(frozen=True)
class Line:
    words: str
    key: str = ""
    is_heading: bool = False


@dataclass(frozen=True)
class Sizes:
    """In pixels, for one height of the letters."""

    letters: int

    @property
    def line(self) -> int:
        return round(self.letters * 1.6)

    @property
    def above_heading(self) -> int:
        return round(self.letters * 0.4)

    @property
    def edge(self) -> int:
        return round(self.letters * 0.9)

    def height(self, lines: list[Line]) -> int:
        headings = sum(line.is_heading for line in lines)
        return 2 * self.edge + len(lines) * self.line + headings * self.above_heading


LARGEST, SMALLEST = Sizes(16), Sizes(10)


def lines_of(reminder: Reminder) -> list[Line]:
    if not reminder.groups:
        return [Line(NOTHING_SET)]
    lines = [Line(f"{reminder.shared} + ...")] if reminder.shared else []
    for title, hotkeys in reminder.groups.items():
        lines.append(Line(title, is_heading=True))
        lines += [Line(name, key) for name, key in hotkeys]
    return lines


def width_on(screen: QRect) -> int:
    return max(NARROWEST, min(round(screen.width() * SHARE), WIDEST))


def fitted(lines: list[Line], width: int, room: int) -> tuple[list[Line], Sizes]:
    """Smaller letters when there are many lines. When that is not enough, the last ones go."""
    letters = max(SMALLEST.letters, min(round(width / 15), LARGEST.letters))
    while letters > SMALLEST.letters and Sizes(letters).height(lines) > room:
        letters -= 1
    sizes = Sizes(letters)
    if sizes.height(lines) <= room:
        return lines, sizes
    shown = list(lines)
    while shown and sizes.height([*shown, Line("")]) > room:
        shown.pop()
    left_out = sum(not line.is_heading for line in lines[len(shown) :])
    return [*shown, Line(f"and {left_out} more")], sizes


class ReminderWindow(QWidget):
    def __init__(self, reminder: Reminder, look: ReminderSettings):
        super().__init__(
            None,
            Qt.WindowType.Tool  # without a button in the taskbar
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Hotkeys")
        self._all = lines_of(reminder)
        self._has_shared = bool(reminder.shared and reminder.groups)
        self._side, self._solid = look.side, SOLID[look.see_through]
        self._lines, self._sizes = self._all, LARGEST

    def show_at_the_side(self) -> None:
        """Of the screen the mouse is on."""
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.setScreen(screen)
        self.setGeometry(self.place_on(screen.availableGeometry()))
        leave_out_of_recordings(self)
        self.show()

    def place_on(self, screen: QRect) -> QRect:
        width = width_on(screen)
        self._lines, self._sizes = fitted(self._all, width, screen.height() - 2 * FROM_EDGE)
        place = QRect(0, 0, width, self._sizes.height(self._lines))
        place.moveCenter(screen.center())
        if self._side == "left":
            place.moveLeft(screen.left() + FROM_EDGE)
        else:
            place.moveRight(screen.right() - FROM_EDGE)
        return place

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ground = QColor(GROUND)
        ground.setAlphaF(self._solid)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ground)
        painter.drawRoundedRect(QRectF(self.rect()), self._sizes.edge, self._sizes.edge)
        top = self._sizes.edge
        for number, line in enumerate(self._lines):
            if line.is_heading:
                top += self._sizes.above_heading
            self._paint_line(painter, line, top)
            top += self._sizes.line
            if number == 0 and self._has_shared:
                self._paint_rule(painter, top)

    def _paint_line(self, painter: QPainter, line: Line, top: int) -> None:
        edge = self._sizes.edge
        room = QRect(edge, top, self.width() - 2 * edge, self._sizes.line)
        font = self._font(is_strong=line.is_heading)
        colour = HEADING if line.is_heading else WORDS
        key_font = self._font(is_strong=True)
        key_width = QFontMetrics(key_font).horizontalAdvance(line.key) if line.key else 0
        left = room.adjusted(0, 0, -key_width - edge // 2 if line.key else 0, 0)
        words = QFontMetrics(font).elidedText(line.words, Qt.TextElideMode.ElideRight, left.width())
        _write(painter, left, words, font, colour, Qt.AlignmentFlag.AlignLeft)
        _write(painter, room, line.key, key_font, WORDS, Qt.AlignmentFlag.AlignRight)

    def _paint_rule(self, painter: QPainter, top: int) -> None:
        colour = QColor(WORDS)
        colour.setAlphaF(0.3)
        edge = self._sizes.edge
        painter.fillRect(edge, top, self.width() - 2 * edge, 1, colour)

    def _font(self, is_strong: bool) -> QFont:
        font = QFont(FONT)
        font.setPixelSize(self._sizes.letters)
        font.setWeight(QFont.Weight.DemiBold if is_strong else QFont.Weight.Normal)
        return font


def _write(
    painter: QPainter, room: QRect, words: str, font: QFont, colour: str, side: Qt.AlignmentFlag
) -> None:
    """With a dark edge below, so that it can be read on a bright picture."""
    where = side | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter
    painter.setFont(font)
    for down, shade in ((1, SHADOW), (0, colour)):
        painter.setPen(QColor(shade))
        painter.drawText(QRectF(room.translated(down, down)), where, words)


def leave_out_of_recordings(window: QWidget) -> bool:
    """Whether Windows keeps it out of recordings and streams of the screen."""
    if sys.platform != "win32" or sys.getwindowsversion().build < FIRST_BUILD:
        return False
    change = ctypes.WinDLL("user32").SetWindowDisplayAffinity
    change.argtypes = (wintypes.HWND, wintypes.DWORD)
    return bool(change(int(window.winId()), LEAVE_OUT))
