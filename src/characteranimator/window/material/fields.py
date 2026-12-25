"""The Material 3 places to type in: one line, a search, and many lines."""

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPaintEvent, QPen, QResizeEvent
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QSizePolicy, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.outline import Outline
from characteranimator.window.material.painting import (
    Follower,
    content_colour,
    css,
    rounded,
    smooth_painter,
    tint,
)
from characteranimator.window.material.pressable import draw_drawing, draw_words
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.material.scroll import GlidingBar

SIDE = 16
ICON = 20
MESSAGE_HEIGHT = 20
SEARCH_HEIGHT = 40
WATCHED = (QEvent.Type.FocusIn, QEvent.Type.FocusOut, QEvent.Type.Enter, QEvent.Type.Leave)

FADED = css(scheme.ON_SURFACE, scheme.DISABLED_CONTENT)
WORDS = f"""
    color: {scheme.ON_SURFACE}; font-size: {Type.BODY.pixels}px; font-weight: 400;
    selection-background-color: {scheme.PRIMARY_CONTAINER};
    selection-color: {scheme.ON_PRIMARY_CONTAINER};
    placeholder-text-color: {scheme.ON_SURFACE_VARIANT};
"""
LINE_LOOK = f"""
QLineEdit {{
    background: transparent; border: 0; padding: 0; margin: 0; font-family: "{scheme.FONT}";
    {WORDS}
}}
QLineEdit:disabled {{ color: {FADED}; placeholder-text-color: {FADED}; }}
"""
AREA_LOOK = f"""
QPlainTextEdit {{
    background: transparent; border: 1px solid {scheme.OUTLINE}; padding: 11px;
    border-radius: {Corner.SMALL}px; {WORDS}
}}
QPlainTextEdit:hover {{ border-color: {scheme.ON_SURFACE}; }}
QPlainTextEdit:focus {{ border: 2px solid {scheme.PRIMARY}; padding: 10px; }}
QPlainTextEdit:disabled {{
    border-color: {css(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER)}; color: {FADED};
}}
"""


class _Field(QWidget):
    """A line to type in, inside a box that its kind paints."""

    def __init__(self):
        super().__init__()
        self.line = QLineEdit(self)
        self.line.setStyleSheet(LINE_LOOK)
        self.line.installEventFilter(self)
        self.setFocusProxy(self.line)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def text(self) -> str:
        return self.line.text()

    def set_text(self, words: str) -> None:
        self.line.setText(words)

    def eventFilter(self, _line: QObject, event: QEvent) -> bool:
        if event.type() in WATCHED:
            self.update()
        return False

    def mousePressEvent(self, _event: QMouseEvent) -> None:
        self.line.setFocus(Qt.FocusReason.MouseFocusReason)


class TextField(_Field):
    """An outlined field. `room_for_error` keeps a line free below it for what is wrong.

    Without that room the words of an error are in the tooltip of the field.
    """

    def __init__(self, label: str, placeholder: str = "", room_for_error: bool = False):
        super().__init__()
        self._outline = Outline(self, label)
        self._placeholder = placeholder
        self._room_for_error = room_for_error
        self._error = ""
        self.line.setAccessibleName(label or placeholder)
        self._show_placeholder()

    def set_error(self, words: str) -> None:
        """Say what is wrong, or nothing when all is well."""
        self._error = words
        self.setToolTip(words)
        self.line.setAccessibleDescription(words)
        self._place_line()
        self.update()

    def sizeHint(self) -> QSize:
        height = self._outline.height + MESSAGE_HEIGHT * self._room_for_error
        return QSize(max(200, self._outline.label_width + 2 * SIDE), height)

    def minimumSizeHint(self) -> QSize:
        return QSize(96, self.sizeHint().height())

    def resizeEvent(self, _event: QResizeEvent) -> None:
        self._place_line()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        focused, failed = self.line.hasFocus(), bool(self._error)
        self._outline.paint(painter, SIDE, focused, bool(self.text()), failed)
        self._show_placeholder()
        if not failed:
            return
        box = self._outline.box()
        sign = QRectF(box.right() - SIDE - ICON, box.center().y() - ICON / 2, ICON, ICON)
        draw_drawing(painter, sign, Drawing.WARNING, QColor(scheme.ERROR))
        if self._room_for_error:
            place = QRectF(SIDE, box.bottom() + 2, self.width() - 2 * SIDE, MESSAGE_HEIGHT - 2)
            draw_words(painter, place, self._error, Type.BODY_SMALL, QColor(scheme.ERROR))

    def _show_placeholder(self) -> None:
        """Only while the label does not stand in the same place."""
        words = self._placeholder if self._outline.label_is_away else ""
        if words != self.line.placeholderText():
            self.line.setPlaceholderText(words)

    def _place_line(self) -> None:
        box = self._outline.box().toRect()
        right = SIDE + (ICON + 8 if self._error else 0)
        self.line.setGeometry(box.adjusted(SIDE - 2, 2, 2 - right, -2))


class SearchField(_Field):
    """A pill with a magnifier. Escape or the cross empties it."""

    changed = Signal(str)

    def __init__(self, placeholder: str):
        super().__init__()
        self.line.setPlaceholderText(placeholder)
        self.line.setAccessibleName(placeholder)
        self.line.textChanged.connect(self._show_change)
        self._focus = Follower(self)
        self._clear = IconButton(Drawing.CROSS, "Clear the search")
        self._clear.setParent(self)
        self._clear.clicked.connect(self._empty)
        self._clear.hide()

    def sizeHint(self) -> QSize:
        return QSize(280, SEARCH_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(140, SEARCH_HEIGHT)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self.text():
            self._empty()
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, _event: QResizeEvent) -> None:
        left = SIDE + ICON + 10
        side = SEARCH_HEIGHT
        self.line.setGeometry(left, 2, self.width() - left - side, self.height() - 4)
        self._clear.setGeometry(QRect(self.width() - side, 0, side, side))

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        pill = rounded(QRectF(self.rect()).adjusted(1, 1, -1, -1), self.height() / 2 - 1)
        painter.fillPath(pill, QColor(scheme.SURFACE_CONTAINER_HIGH))
        if self.isEnabled() and self.underMouse():
            painter.fillPath(pill, tint(scheme.ON_SURFACE, scheme.HOVER))
        focus = self._focus.follow(float(self.line.hasFocus()))
        painter.strokePath(pill, QPen(tint(scheme.PRIMARY, focus), 2))
        glass = QRectF(SIDE, (self.height() - ICON) / 2, ICON, ICON)
        colour = content_colour(scheme.ON_SURFACE_VARIANT, self.isEnabled())
        draw_drawing(painter, glass, Drawing.SEARCH, colour)

    def _show_change(self, words: str) -> None:
        self._clear.setVisible(bool(words))
        self.changed.emit(words)

    def _empty(self) -> None:
        self.line.clear()
        self.line.setFocus()


class TextArea(QPlainTextEdit):
    """Many lines of words, or of what a program says when `code` is asked for."""

    def __init__(self, code: bool = False):
        super().__init__()
        family, size = (scheme.CODE_FONT, 12) if code else (scheme.FONT, Type.BODY_LARGE.pixels)
        words = f'QPlainTextEdit {{ font-family: "{family}"; font-size: {size}px; }}'
        self.setStyleSheet(AREA_LOOK + words)
        self.setVerticalScrollBar(GlidingBar())
