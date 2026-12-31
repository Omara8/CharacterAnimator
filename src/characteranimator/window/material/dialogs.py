"""Questions and messages in front of a dimmed window."""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPaintEvent, QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Button, Look
from characteranimator.window.material.card import words_label
from characteranimator.window.material.fields import TextField
from characteranimator.window.material.motion import Curve, Motion, Speed
from characteranimator.window.material.painting import rounded, smooth_painter, tint
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.material.scroll import ScrollArea

DIMMED = 0.6
SMALLEST, WIDEST = 320, 560
EDGE = 24  # free space between the sheet and the edge of the window
RISE = 24  # how far the sheet comes up while it appears
QUESTION_WIDTH = 400
SIGN = 24


class Dialog(QDialog):
    """Dims the window of `parent` and shows a rounded sheet in its middle.

    Put things in `content`, and buttons with `add_action`. When the window is too small for the
    content, it scrolls above the buttons. Without a parent only the sheet is shown.
    """

    def __init__(self, title: str, parent: QWidget | None, drawing: Drawing | None = None):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("QDialog { background: transparent; border: 0; }")
        self._behind = parent.window() if parent else None
        self._wanted_width = 0
        self._share = 0.0  # of the window, for a sheet that fills it
        self._answer: int | None = None
        self._sheet = _Sheet(self)
        self._sheet.installEventFilter(self)
        self.content = QVBoxLayout()
        self.content.setSpacing(16)
        self._actions = QHBoxLayout()
        self._actions.setSpacing(8)
        self._actions.addStretch(1)
        layout = QVBoxLayout(self._sheet)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(16)
        heading = words_label(title, Type.TITLE_LARGE, wrap=True)
        if drawing:
            layout.addWidget(_sign(drawing))
            heading.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(heading)
        layout.addWidget(_ContentRoom(self.content), 1)
        layout.addSpacing(4)
        layout.addLayout(self._actions)
        self._way = Motion(self, self._show_way, Speed.MEDIUM, Curve.ENTER)
        self._way.finished.connect(self._finish)
        if self._behind:
            self._behind.installEventFilter(self)

    def add_action(self, button: QPushButton) -> None:
        """Another button at the end of the bottom row."""
        self._actions.addWidget(button)

    def set_sheet_width(self, width: int) -> None:
        """How wide the sheet would like to be. It never gets larger than the window."""
        self._wanted_width = width
        self._place()

    def fill_with(self, widget: QWidget, share: float, widest: int = 0) -> None:
        """Give `widget` all the room of a sheet that takes this share of the window.

        `widest` keeps lines of text short enough to read.
        """
        policy = widget.sizePolicy()
        policy.setVerticalPolicy(QSizePolicy.Policy.Ignored)
        widget.setSizePolicy(policy)
        self.content.addWidget(widget, 1)
        self._share, self._wanted_width = share, widest
        self._place()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._place()
        self._way.jump_to(0)
        self._way.glide_to(1)

    def done(self, answer: int) -> None:
        """Fade out, then give the answer."""
        if self._answer is not None:
            return
        self._answer = answer
        if not self.isVisible():
            self._finish()
            return
        self._way.setDuration(Speed.QUICK)
        self._way.glide_to(0)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        moved = event.type() in (QEvent.Type.Move, QEvent.Type.Resize)
        fits_anew = event.type() == QEvent.Type.LayoutRequest
        if (watched is self._behind and moved) or (watched is self._sheet and fits_anew):
            self._place()
        return False

    def paintEvent(self, _event: QPaintEvent) -> None:
        if self._covers_window():
            smooth_painter(self).fillRect(
                self._covered(), tint(scheme.SURFACE_CONTAINER_LOWEST, DIMMED)
            )

    def _finish(self) -> None:
        """The end of a movement; only the one on the way out has an answer to give."""
        if self._answer is not None:
            answer, self._answer = self._answer, None
            self._way.setDuration(Speed.MEDIUM)
            super().done(answer)
            if self._covers_window():
                self._behind.activateWindow()

    def _covers_window(self) -> bool:
        behind = self._behind
        return behind is not None and behind.isVisible() and not behind.isMinimized()

    def _covered(self) -> QRect:
        return self._behind.geometry().translated(-self.pos())

    def _place(self) -> None:
        if self._covers_window():
            space = self._behind.geometry()
            self._sheet.resize(self._sheet_size(space.size(), EDGE))
            sheet = _centred(self._sheet.size(), space)
            self.setGeometry(space.united(sheet))
        else:
            space = self.screen().availableGeometry()
            self._sheet.resize(self._sheet_size(space.size(), 0))
            self.setGeometry(_centred(self._sheet.size(), space))
        self._show_way(self._way.now)

    def _sheet_size(self, space: QSize, edge: int) -> QSize:
        """`edge` is kept free at every side of the space."""
        room = space - QSize(2 * edge, 2 * edge)
        if self._share:
            filled = (space * self._share).boundedTo(room)
            return QSize(min(filled.width(), self._wanted_width or room.width()), filled.height())
        layout = self._sheet.layout()
        layout.activate()
        wanted = self._wanted_width or min(layout.sizeHint().width(), WIDEST)
        width = max(SMALLEST, min(wanted, room.width()))
        height = layout.sizeHint().height()
        if layout.hasHeightForWidth():
            height = layout.heightForWidth(width)
        return QSize(width, min(height, room.height()))

    def _show_way(self, way: float) -> None:
        """0 is gone, 1 is completely there."""
        self.setWindowOpacity(way)
        resting = _centred(self._sheet.size(), self.rect())
        if self._covers_window():
            resting.translate(0, round(RISE * (1 - way)))
        self._sheet.move(resting.topLeft())


class _ContentRoom(ScrollArea):
    """Asks for all the room its content wants, and scrolls when it gets less."""

    def __init__(self, content: QVBoxLayout):
        inside = QWidget()
        inside.setLayout(content)
        content.setContentsMargins(0, 0, 0, 0)
        super().__init__(inside)

    def sizeHint(self) -> QSize:
        return self.widget().sizeHint()

    def hasHeightForWidth(self) -> bool:
        return self.widget().hasHeightForWidth()

    def heightForWidth(self, width: int) -> int:
        """Never less than what the content needs before it scrolls."""
        inside = self.widget()
        return max(inside.heightForWidth(width), inside.minimumSizeHint().height())

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
        return super().event(event)


class _Sheet(QFrame):
    def paintEvent(self, _event: QPaintEvent) -> None:
        shape = rounded(QRectF(self.rect()), Corner.EXTRA_LARGE)
        smooth_painter(self).fillPath(shape, QColor(scheme.SURFACE_CONTAINER_HIGH))


def ask(parent: QWidget | None, title: str, words: str, yes: str, danger: bool = False) -> bool:
    """A question with Cancel and `yes`. With `danger`, Enter means Cancel."""
    dialog = _message(parent, title, words, Drawing.WARNING if danger else None)
    cancel = _closing(dialog, "Cancel", Look.TEXT, dialog.reject)
    agree = _closing(dialog, yes, Look.DANGER if danger else Look.FILLED, dialog.accept)
    _prefer(cancel if danger else agree)
    return _run(dialog)


def ask_text(
    parent: QWidget | None, title: str, label: str, yes: str, start: str = ""
) -> str | None:
    """A question answered by typing. None when cancelled; an empty answer is not possible."""
    dialog = Dialog(title, parent)
    dialog.set_sheet_width(QUESTION_WIDTH)
    field = TextField(label)
    dialog.content.addWidget(field)
    _closing(dialog, "Cancel", Look.TEXT, dialog.reject)
    agree = _closing(dialog, yes, Look.FILLED, dialog.accept)
    agree.setDefault(True)
    field.line.textChanged.connect(lambda words: agree.setEnabled(bool(words.strip())))
    agree.setEnabled(bool(start.strip()))
    field.set_text(start)
    field.line.selectAll()
    field.line.setFocus()
    return field.text().strip() if _run(dialog) else None


def tell(parent: QWidget | None, title: str, words: str) -> None:
    """A message to read and close."""
    dialog = _message(parent, title, words)
    _prefer(_closing(dialog, "OK", Look.TEXT, dialog.accept))
    _run(dialog)


def _message(
    parent: QWidget | None, title: str, words: str, drawing: Drawing | None = None
) -> Dialog:
    dialog = Dialog(title, parent, drawing)
    dialog.set_sheet_width(QUESTION_WIDTH)
    dialog.content.addWidget(words_label(words, Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True))
    dialog.setAccessibleDescription(words)
    return dialog


def _closing(dialog: Dialog, words: str, look: Look, close: Callable[[], None]) -> Button:
    button = Button(words, look)
    button.clicked.connect(close)
    dialog.add_action(button)
    return button


def _prefer(button: Button) -> None:
    """Enter presses it, and it has the focus when the dialog appears."""
    button.setDefault(True)
    button.setFocus()


def _run(dialog: Dialog) -> bool:
    agreed = dialog.exec() == QDialog.DialogCode.Accepted
    dialog.deleteLater()
    return agreed


def _sign(drawing: Drawing) -> QLabel:
    label = QLabel()
    label.setStyleSheet("QLabel { background: transparent; border: 0; }")
    label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    label.setPixmap(picture(drawing, scheme.SECONDARY, SIGN))
    label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    return label


def _centred(size: QSize, space: QRect) -> QRect:
    result = QRect(space.topLeft(), size)
    result.moveCenter(space.center())
    return result
