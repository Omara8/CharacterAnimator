"""The frame around one open video: its name, its steps as tabs, and the buttons to the next one."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.scheme import Type
from characteranimator.window.short_text import ShortText
from characteranimator.window.video_steps import VideoSteps
from characteranimator.window.widgets import button, row, text

LOOK, PREVIEW, MAKE = "Look", "Preview", "Make"


class StepFrame(QWidget):
    """Shows one page for each step. Every page has `open_video`."""

    closed = Signal()

    def __init__(
        self,
        pages: dict[str, QWidget],
        beside_name: QWidget | None = None,
        below: QWidget | None = None,
    ):
        """`beside_name` stands at the end of the first line, `below` at the start of the last."""
        super().__init__()
        self.setProperty("role", "page")
        self._video = ""
        self._named = pages
        self._name = ShortText("", Type.TITLE_LARGE)
        back = IconButton(Drawing.BACK, "Back to your videos")
        back.clicked.connect(self._close)
        self._tabs = VideoSteps(list(pages))
        self._pages = PageStack()
        for page in pages.values():
            self._pages.addWidget(page)
        self._tabs.picked.connect(lambda index: self.show_tab(self._pages.widget(index)))
        self._hint = text("", "muted", wrap=True)
        self._before = button("Back", lambda: self._go(-1), Look.TEXT)
        self._next = button("", lambda: self._go(1), Look.FILLED)
        top = row(back, gap=8)
        top.addWidget(self._name, 1)
        if beside_name:
            top.addWidget(beside_name)
        bottom = row(gap=12)
        if below:
            bottom.addWidget(below)
        bottom.addWidget(self._hint, 1)
        bottom.addWidget(self._before)
        bottom.addWidget(self._next)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 12, 24, 16)
        layout.setSpacing(0)
        layout.addLayout(top)
        layout.addWidget(self._tabs)
        layout.addSpacing(16)
        layout.addWidget(self._pages, 1)
        layout.addSpacing(12)
        layout.addLayout(bottom)

    def open_at(self, video: str, step: str) -> None:
        self._save()
        self._video = video
        self._name.set_words(video)
        self.show_tab(self._named[step])

    def show_tab(self, page: QWidget) -> None:
        """Each step reads the video again, because another one may have changed it."""
        self._save()
        page.open_video(self._video)
        self._pages.show_page(page, glide=page is not self._named[PREVIEW])
        self._tabs.choose(self._pages.indexOf(page))
        self._show_progress()

    def hideEvent(self, event: QHideEvent) -> None:
        self._save()
        super().hideEvent(event)

    def _save(self) -> None:
        """Keeps what was typed, before another page is shown."""
        raise NotImplementedError

    def _progress(self) -> tuple[set[str], str]:
        """The steps that need nothing more, and what to say about the one in sight."""
        raise NotImplementedError

    @property
    def _step(self) -> str:
        """The name of the step in sight."""
        return list(self._named)[self._pages.currentIndex()]

    def _show_progress(self) -> None:
        if not self._video:
            return
        done, hint = self._progress()
        self._tabs.show_done([name in done for name in self._named])
        self._hint.setText(hint)
        names, index = list(self._named), self._pages.currentIndex()
        self._before.setVisible(index > 0)
        is_last = index == len(names) - 1
        self._next.setVisible(not is_last)
        if not is_last:
            self._next.setText(f"Next: {names[index + 1]}")

    def _go(self, steps: int) -> None:
        self.show_tab(self._pages.widget(self._pages.currentIndex() + steps))

    def _close(self) -> None:
        self._save()
        self.closed.emit()
