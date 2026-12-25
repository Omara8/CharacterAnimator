"""A short message that slides up at the bottom and leaves by itself."""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QRectF, QTimer
from PySide6.QtGui import (
    QAccessible,
    QAccessibleAnnouncementEvent,
    QColor,
    QEnterEvent,
    QPaintEvent,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import SLIM, Paints, WordButton
from characteranimator.window.material.card import words_label
from characteranimator.window.material.motion import Curve, Motion, Speed
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.scheme import Corner, Type

EDGE = 24  # free space around it inside the host
WIDEST = 560
HEIGHT = 48
SHORTEST_STAY = 4000  # milliseconds
STAY_PER_LETTER = 60
STAY_WITH_ACTION = 8000


class Snackbar(QFrame):
    """Lives in `host` and shows one message at a time; a new one takes the place of the old."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self._host = host
        self._action: Callable[[], object] | None = None
        self._label = words_label("", Type.BODY, scheme.INVERSE_ON_SURFACE, wrap=True)
        self._button = WordButton("", None, Paints("", scheme.INVERSE_PRIMARY), SLIM)
        self._button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._button.clicked.connect(self._act)
        layout = QHBoxLayout(self)
        layout.setSpacing(8)
        layout.addWidget(self._label, 1)
        layout.addWidget(self._button)
        self._height = Motion(self, self._place, Speed.MEDIUM, Curve.ENTER)
        self._height.finished.connect(self._hide_when_down)
        self._stay = QTimer(self, singleShot=True)
        self._stay.timeout.connect(self.leave)
        host.installEventFilter(self)
        self.hide()

    @property
    def words(self) -> str:
        return self._label.text()

    def say(
        self, words: str, action_words: str = "", action: Callable[[], object] | None = None
    ) -> None:
        """Show `words` and, when given, a button that runs `action`."""
        self._action = action
        self._label.setText(words)
        self._button.setText(action_words)
        self._button.updateGeometry()
        self._button.setVisible(bool(action_words))
        self.layout().setContentsMargins(16, 4, 8 if action_words else 16, 4)
        self._fit()
        self.show()
        self.raise_()
        self._height.glide_to(1)
        stay = max(SHORTEST_STAY, STAY_PER_LETTER * len(words))
        self._stay.start(max(stay, STAY_WITH_ACTION) if action_words else stay)
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self, words))

    def leave(self) -> None:
        self._stay.stop()
        self._height.glide_to(0)

    def eventFilter(self, _host: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize and not self.isHidden():
            self._fit()
        return False

    def enterEvent(self, event: QEnterEvent) -> None:
        """Nobody loses a message they are pointing at."""
        super().enterEvent(event)
        self._stay.stop()

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self._stay.start(SHORTEST_STAY)

    def paintEvent(self, _event: QPaintEvent) -> None:
        shape = rounded(QRectF(self.rect()), Corner.SMALL)
        smooth_painter(self).fillPath(shape, QColor(scheme.INVERSE_SURFACE))

    def _act(self) -> None:
        action = self._action
        self.leave()
        if action:
            action()

    def _fit(self) -> None:
        layout = self.layout()
        layout.activate()
        margins = layout.contentsMargins()
        words = self._label.fontMetrics().horizontalAdvance(self.words) + 2
        button = 0
        if self._action_is_shown():
            button = self._button.sizeHint().width() + layout.spacing()
        wanted = words + button + margins.left() + margins.right()
        width = min(wanted, WIDEST, self._host.width() - 2 * EDGE)
        self.resize(width, max(HEIGHT, layout.heightForWidth(width)))
        self._place(self._height.now)

    def _action_is_shown(self) -> bool:
        return not self._button.isHidden()

    def _place(self, way: float) -> None:
        """0 is just below the host, 1 is its resting place."""
        left = (self._host.width() - self.width()) // 2
        self.move(left, round(self._host.height() - (self.height() + EDGE) * way))

    def _hide_when_down(self) -> None:
        if not self._height.now:
            self.hide()
