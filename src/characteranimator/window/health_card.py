"""One thing the app needs, on a card: short when it is ready, with help when it is not."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QWidget

from characteranimator.app.health import HealthItem, HealthReport
from characteranimator.doctor.status import Status
from characteranimator.window.health_actions import fixing_buttons, look_of
from characteranimator.window.health_mark import HealthMark
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.material.card import Card
from characteranimator.window.widgets import breakable, column, row, text


class HealthCard(Card):
    """Follows its item in the monitor by itself."""

    def __init__(self, item: HealthItem, monitor: HealthMonitor):
        super().__init__(QHBoxLayout())
        self._item = item
        self._mark = HealthMark()
        self._word = text("Waiting", "name")
        self._found = text("", "path", wrap=True)
        self._problem = text("", "muted", wrap=True)
        self._fix = text("", wrap=True)
        self._buttons = QWidget()
        self._buttons.setLayout(row(*fixing_buttons(item, monitor, self), None, gap=8))
        self._buttons.layout().setContentsMargins(0, 8, 0, 0)
        self._buttons.hide()
        words = column(
            text(item.purpose, "muted", wrap=True),
            self._found,
            self._problem,
            self._fix,
            self._buttons,
            gap=4,
        )
        words.insertLayout(0, row(text(item.title, "heading"), None, self._word))
        layout = self.layout()
        layout.setSpacing(16)
        layout.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(words, 1)
        self._show_details("", "", "")
        monitor.checking.connect(self._show_checking)
        monitor.changed.connect(self._show_report)
        for report in monitor.reports:
            self._show_report(report)

    @property
    def word(self) -> str:
        """The state in words."""
        return self._word.text()

    def _show_checking(self, key: str) -> None:
        if key != self._item.key:
            return
        self._show_word("Checking")
        self._mark.show_checking()
        self._buttons.setEnabled(False)

    def _show_report(self, report: HealthReport) -> None:
        if report.item.key != self._item.key:
            return
        word, tone = look_of(report)
        self._show_word(word)
        self._mark.show_tone(tone)
        self._show_details(report.found, report.problem, report.fix)
        self._buttons.setVisible(report.status is not Status.READY)
        self._buttons.setEnabled(True)

    def _show_word(self, word: str) -> None:
        self._word.setText(word)
        self.setAccessibleName(f"{self._item.title}: {word}")

    def _show_details(self, found: str, problem: str, fix: str) -> None:
        for label, words in (
            (self._found, found and f"Found: {breakable(found)}"),
            (self._problem, problem),
            (self._fix, fix),
        ):
            label.setText(words)
            label.setVisible(bool(words))
