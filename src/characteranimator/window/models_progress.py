"""How far a download is, with a button to stop it, and afterwards how it ended."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from characteranimator.downloads.items import Progress
from characteranimator.window.icons import Drawing
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.models_words import progress_words
from characteranimator.window.models_work import ModelWork
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row, text


class ProgressPanel(QWidget):
    """Follows the work by itself, and is hidden while there is nothing to tell."""

    def __init__(self, work: ModelWork):
        super().__init__()
        self._work = work
        self._words = text("", "name", wrap=True)
        self._percent = text("", "name")
        self._line = LinearProgress()
        self._stop = button("Stop", work.stop, drawing=Drawing.STOP)
        self._running = QWidget()
        about = row(self._words, self._percent, gap=16)
        about.setStretch(0, 1)
        bar = column(gap=8)
        bar.addLayout(about)
        bar.addWidget(self._line)
        line = row(gap=16)
        line.addLayout(bar, 1)
        line.addWidget(self._stop, 0, Qt.AlignmentFlag.AlignVCenter)
        self._running.setLayout(line)
        self._ending = Banner("", Tone.QUIET)
        self.setLayout(column(self._running, self._ending))
        work.changed.connect(self._show_work)
        work.progressed.connect(self._show_progress)
        self._show_work()

    def _show_work(self) -> None:
        work = self._work
        self._running.setVisible(work.is_working)
        self._stop.setVisible(work.can_stop)
        self._ending.setVisible(work.ending is not None)
        has_news = work.is_working or work.ending is not None
        if self.parentWidget() or not has_news:  # without a parent it would be a window
            self.setVisible(has_news)
        if work.ending:
            self._ending.show_words(work.ending.words, work.ending.tone)
        if work.is_stopping:
            self._show_unknown("Stopping")
        elif work.progress:
            self._show_progress(work.progress)
        elif work.is_working:
            self._show_unknown("Getting ready")

    def _show_progress(self, progress: Progress) -> None:
        if self._work.is_stopping:
            return
        words = progress_words(progress, self._work.name(progress.item_id))
        if not progress.total_bytes:
            self._show_unknown(words)
            return
        fraction = min(1.0, progress.done_bytes / progress.total_bytes)
        self._words.setText(words)
        self._percent.setText(f"{fraction:.0%}")
        self._line.set_fraction(fraction)

    def _show_unknown(self, words: str) -> None:
        self._words.setText(words)
        self._percent.setText("")
        self._line.set_fraction(0)
        self._line.set_busy(True)
