"""The list of voices that opens below a box. Each voice can be heard before it is picked."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPaintEvent
from PySide6.QtWidgets import QFrame, QLabel, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.card import Pressing, words_label
from characteranimator.window.material.menu import PADDING, make_see_through, paint_surface
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.state_layer import StateLayer
from characteranimator.window.short_text import ShortText
from characteranimator.window.sound_player import SoundPlayer
from characteranimator.window.widgets import column, row, sign

DISTANCE = 4  # between the box and its list
LINE_HEIGHT = 48
SIDE = 8
SIGN = 20
SIGN_ROOM = 40  # as wide as a play button, so that all words begin at the same place
NARROWEST, WIDEST = 260, 440
STEPS = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}


@dataclass(frozen=True)
class MenuEntry:
    """One line. It begins with a play button for its `sound`, or with its `drawing`."""

    words: str
    action: Callable[[], object]
    note: str = ""
    drawing: Drawing | None = None
    sound: Path | None = None
    is_chosen: bool = False


class VoiceMenu(QFrame):
    """It closes, and falls silent, when a line is picked or something else is pressed."""

    def __init__(
        self,
        parent: QWidget,
        heading: str,
        voices: Sequence[MenuEntry],
        others: Sequence[MenuEntry],
    ):
        """`others` stand below a line that parts them from the voices."""
        super().__init__(parent, Qt.WindowType.Popup)
        make_see_through(self)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        self._player = SoundPlayer(self)
        self._player.changed.connect(self._show_playing)
        self.lines = [self._line(entry) for entry in (*voices, *others)]
        title = words_label(heading, Type.LABEL_SMALL, scheme.ON_SURFACE_VARIANT)
        title.setContentsMargins(2 * SIDE, 4, 2 * SIDE, 4)
        parts = column(title, *self.lines[: len(voices)], gap=0)
        if voices and others:
            parts.addWidget(_Separator())
        for line in self.lines[len(voices) :]:
            parts.addWidget(line)
        self._inside = QWidget()
        self._inside.setLayout(parts)
        self._area = ScrollArea(self._inside)
        layout = column(self._area)
        layout.setContentsMargins(1, PADDING, 1, PADDING)
        self.setLayout(layout)

    def open_at(self, field: QRect) -> None:
        """Below `field`, a place on the screen, or above it when there is no room."""
        screen = self.parentWidget().screen().availableGeometry()
        wanted = self._inside.sizeHint() + QSize(2, 2 * PADDING)
        width = max(field.width(), min(max(wanted.width(), NARROWEST), WIDEST))
        area = QRect(QPoint(), QSize(width, wanted.height()).boundedTo(screen.size()))
        area.moveTopLeft(field.bottomLeft() + QPoint(0, DISTANCE))
        if area.bottom() > screen.bottom():
            area.moveBottom(field.top() - DISTANCE)
        area.moveTop(max(area.top(), screen.top()))
        area.moveRight(min(area.right(), screen.right()))
        area.moveLeft(max(area.left(), screen.left()))
        self.setGeometry(area)
        self.show()
        chosen = next((line for line in self.lines if line.entry.is_chosen), self.lines[0])
        self._go_to(chosen, Qt.FocusReason.PopupFocusReason)

    def paintEvent(self, _event: QPaintEvent) -> None:
        paint_surface(smooth_painter(self), self)

    def _line(self, entry: MenuEntry) -> "MenuLine":
        line = MenuLine(entry)
        line.pressed.connect(lambda: self._pick(entry))
        line.stepped.connect(lambda steps: self._step(line, steps))
        line.play.clicked.connect(lambda _checked: self._play(line))
        return line

    def _pick(self, entry: MenuEntry) -> None:
        self.close()
        entry.action()

    def _step(self, line: "MenuLine", steps: int) -> None:
        other = self.lines[(self.lines.index(line) + steps) % len(self.lines)]
        self._go_to(other, Qt.FocusReason.TabFocusReason)

    def _go_to(self, line: "MenuLine", reason: Qt.FocusReason) -> None:
        line.setFocus(reason)
        self._area.ensureWidgetVisible(line, 0, 0)

    def _play(self, line: "MenuLine") -> None:
        try:
            self._player.toggle(line.entry.sound)
        except OSError:
            line.play.setEnabled(False)
            line.play.setToolTip("This sound file cannot be read")

    def _show_playing(self) -> None:
        for line in self.lines:
            line.show_playing(self._player.is_playing(line.entry.sound))


class MenuLine(Pressing, QFrame):
    """A press on its play button does not pick it."""

    pressed = Signal()
    stepped = Signal(int)  # up or down to another line, with the arrow keys

    def __init__(self, entry: MenuEntry):
        super().__init__()
        self.entry = entry
        self._is_held = False
        self._layer = StateLayer(self, scheme.ON_SURFACE)
        self.play = IconButton(Drawing.PLAY, f"Hear {entry.words}")
        words = column(None, ShortText(entry.words, Type.LABEL), gap=0)
        if entry.note:
            words.addWidget(ShortText(entry.note, Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT))
        words.addStretch(1)
        layout = row(self.play if entry.sound else _leading_sign(entry.drawing), gap=SIDE)
        layout.addLayout(words, 1)
        if entry.is_chosen:
            layout.addWidget(sign(Drawing.TICK, SIGN))
        layout.setContentsMargins(SIDE, 0, 2 * SIDE, 0)
        self.setLayout(layout)
        self.setFixedHeight(LINE_HEIGHT)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"{entry.words}, chosen" if entry.is_chosen else entry.words)
        self.setAccessibleDescription(entry.note)

    def show_playing(self, is_playing: bool) -> None:
        self.play.set_drawing(Drawing.PAUSE if is_playing else Drawing.PLAY)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        super().mousePressEvent(event)
        self._is_held = event.isAccepted()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """The end of the press that opened the list is not a choice."""
        if self._is_held:
            self._is_held = False
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in STEPS:
            self.stepped.emit(STEPS[event.key()])
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        area = QRectF(self.rect())
        if self.entry.is_chosen:
            painter.fillRect(area, QColor(scheme.SECONDARY_CONTAINER))
        self._layer.paint(painter, rounded(area, 0))
        self._layer.paint_focus_ring(painter, rounded(area.adjusted(1, 1, -1, -1), 0))


def _leading_sign(drawing: Drawing) -> QLabel:
    result = sign(drawing, SIGN)
    result.setFixedWidth(SIGN_ROOM)
    result.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return result


class _Separator(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(2 * PADDING + 1)

    def paintEvent(self, _event: QPaintEvent) -> None:
        line = QRect(0, PADDING, self.width(), 1)
        smooth_painter(self).fillRect(line, QColor(scheme.OUTLINE_VARIANT))
