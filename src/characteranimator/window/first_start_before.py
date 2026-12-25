"""The first start, for people who have an earlier copy of the app: takes over what is in it."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QWidget

from characteranimator.app.carry_over import CarryOver, Summary
from characteranimator.window.background import Background
from characteranimator.window.material import dialogs
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import Banner
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words, row

KEEP = (
    "Keep the old folder: your videos, AI models, voice recordings and helper programs stay in it "
    "and are used from there."
)


class EarlierCopy(QWidget):
    """Shows what an earlier copy has, and brings it only when the user agrees."""

    busy = Signal(bool)
    brought = Signal()

    def __init__(self, carry_over: CarryOver, background: Background):
        super().__init__()
        self._carry_over = carry_over
        self._background = background
        self._button = button("I used CharacterAnimator before", self._choose, Look.TEXT)
        self._message = Banner("", Tone.QUIET)
        self._message.hide()
        layout = column()
        layout.addLayout(row(self._button, None))
        layout.addWidget(self._message)
        self.setLayout(layout)

    def _choose(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Where is your earlier CharacterAnimator?")
        if chosen:
            folder = Path(chosen)
            self._run(
                "Looking at your earlier copy…", lambda: self._carry_over.look(folder), self._ask
            )

    def _ask(self, found: Summary) -> None:
        self._end()
        words = "\n".join(found.lines)
        if found.is_empty:
            self._say(words, Tone.QUIET)
        elif dialogs.ask(self, "Bring this over?", f"{words}\n\n{KEEP}", "Bring it over"):
            self._run(
                "Bringing it over. This can take a while…",
                lambda: self._carry_over.bring(found.folder),
                self._show_done,
            )

    def _show_done(self, brought: Summary) -> None:
        self._end()
        left_out = "".join(f"\nLeft out. {reason}" for reason in brought.left_out)
        tone = Tone.WARNING if left_out else Tone.GOOD
        self._say(f"Your earlier copy was brought over. {KEEP}{left_out}", tone)
        self.brought.emit()

    def _show_failure(self, error: Exception) -> None:
        self._end()
        self._say(error_words(error), Tone.BAD)

    def _run(
        self, words: str, work: Callable[[], Summary], then: Callable[[Summary], None]
    ) -> None:
        self._say(words, Tone.ACTIVE)
        self._button.setEnabled(False)
        self.busy.emit(True)
        self._background.run(work, then, self._show_failure)

    def _end(self) -> None:
        self._message.hide()
        self._button.setEnabled(True)
        self.busy.emit(False)

    def _say(self, words: str, tone: Tone) -> None:
        self._message.show_words(words, tone)
        self._message.show()
