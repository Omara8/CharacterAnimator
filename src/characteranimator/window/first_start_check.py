"""The live check of the first start: one line for everything the app looks at."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.health import HEALTH_ITEMS, HealthItem, HealthReport
from characteranimator.window.first_start_page import step_page
from characteranimator.window.health_actions import look_of
from characteranimator.window.health_mark import HealthMark
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.list_item import ListItem
from characteranimator.window.widgets import button, column, row, text

WIDEST = 1080


class CheckStep(QWidget):
    done = Signal()

    def __init__(self, monitor: HealthMonitor):
        super().__init__()
        self._monitor = monitor
        self._title = text("Checking your PC", "huge")
        self._note = text("", "muted")
        self._marks = {item.key: HealthMark() for item in HEALTH_ITEMS}
        self._words = {item.key: text("Waiting", "name") for item in HEALTH_ITEMS}
        self._again = button("Check again", monitor.check_all, Look.TEXT, Drawing.AGAIN)
        self._next = button("Continue", self.done.emit, Look.FILLED)
        lists = row(
            self._list("Needed", [item for item in HEALTH_ITEMS if item.required]),
            self._list("Optional", [item for item in HEALTH_ITEMS if not item.required]),
            gap=16,
        )
        lists.setStretch(0, 1)
        lists.setStretch(1, 1)
        self.setLayout(
            step_page(self._title, self._note, lists, row(self._again, None, self._next), WIDEST)
        )
        monitor.checking.connect(self._show_checking)
        monitor.changed.connect(self._show_result)

    def _list(self, title: str, items: list[HealthItem]) -> QWidget:
        lines = [
            ListItem(
                item.title, item.purpose, self._marks[item.key], trailing=[self._words[item.key]]
            )
            for item in items
        ]
        card = Card(column(*lines, gap=0))
        card.layout().setContentsMargins(0, 8, 0, 8)
        group = QWidget()
        group.setLayout(column(text(title, "section"), card, None))
        return group

    def _show_checking(self, key: str) -> None:
        self._marks[key].show_checking()
        self._words[key].setText("Checking")
        self._title.setText("Checking your PC")
        self._note.setText("This takes a few seconds. Nothing is changed.")
        self._again.setEnabled(False)
        self._next.setEnabled(False)

    def _show_result(self, report: HealthReport) -> None:
        word, tone = look_of(report)
        self._marks[report.item.key].show_tone(tone)
        self._words[report.item.key].setText(word)
        if self._monitor.is_checking:
            return
        self._again.setEnabled(True)
        self._next.setEnabled(True)
        self._title.setText(needed_title(self._monitor))
        self._note.setText("The check is done. Nothing was changed.")
        self._next.setText("See what is missing" if self._monitor.blockers else "Continue")


def needed_title(monitor: HealthMonitor) -> str:
    count = len(monitor.blockers)
    if count == 0:
        return "Everything needed is ready"
    return "1 needed item is not ready" if count == 1 else f"{count} needed items are not ready"
