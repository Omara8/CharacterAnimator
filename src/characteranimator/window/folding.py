"""Things that fold open and shut, so that what stands below them glides instead of jumping."""

from PySide6.QtCore import QEvent, QSize
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.window.material.chips import Banner
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.theme import Tone


class Fold(QWidget):
    """Shows or hides one widget. `gap` is free room above it that folds away with it."""

    def __init__(self, content: QWidget, gap: int = 0):
        super().__init__()
        self._content = content
        self._gap = gap
        self._is_open = True
        self._part = Motion(self, self._change_height, Speed.MEDIUM, start=1)
        self._part.finished.connect(self._leave_when_shut)
        content.setParent(self)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def set_open(self, is_open: bool) -> None:
        """Glides only when someone can see it."""
        if is_open == self._is_open:
            return
        self._is_open = is_open
        above = self.parentWidget()
        if above and above.isVisible():
            self.setVisible(True)
            self._part.glide_to(float(is_open))
        else:
            self._part.jump_to(float(is_open))
            self.setVisible(is_open)

    def heightForWidth(self, width: int) -> int:
        return round((self._gap + self._full_height(width)) * self._part.now)

    def sizeHint(self) -> QSize:
        width = self._content.sizeHint().width()
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        return QSize(self._content.minimumSizeHint().width(), 0)

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.LayoutRequest:  # the content became higher or lower
            self._place_content()
            self.updateGeometry()
        return super().event(event)

    def resizeEvent(self, _event: QResizeEvent) -> None:
        self._place_content()

    def _change_height(self, _part: float) -> None:
        """Tells everything around it at once: Qt keeps the old height of a widget further out
        until its turn comes, and then squeezes what stands beside this one."""
        around = self
        while around and not around.isWindow():
            around.updateGeometry()
            around = around.parentWidget()

    def _place_content(self) -> None:
        width = self.width()
        height = self._full_height(width)
        self._content.setGeometry(0, self._gap, width, height)
        if self._content.height() != height:  # a banner learns its limit from its new width
            self._content.resize(width, height)

    def _full_height(self, width: int) -> int:
        content = self._content
        if content.hasHeightForWidth():
            return content.heightForWidth(width)
        return content.sizeHint().expandedTo(content.minimumSize()).height()

    def _leave_when_shut(self) -> None:
        if not self._is_open:
            self.hide()


class Notice(Fold):
    """A banner that is only there while it has something to say."""

    def __init__(self, tone: Tone, gap: int = 0):
        self._banner = Banner("", tone)
        super().__init__(self._banner, gap)
        self.set_open(False)

    @property
    def words(self) -> str:
        return self._banner.words

    def say(self, words: str, tone: Tone) -> None:
        self._banner.show_words(words, tone)
        self.set_open(True)

    def say_if_any(self, words: str, tone: Tone) -> None:
        """Leaves when there are no words."""
        if words:
            self.say(words, tone)
        else:
            self.leave()

    def leave(self) -> None:
        self.set_open(False)
