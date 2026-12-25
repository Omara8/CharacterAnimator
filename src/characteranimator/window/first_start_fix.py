"""The step of the first start that helps with everything the check did not find."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QWidget

from characteranimator.app.health import HEALTH_ITEMS
from characteranimator.doctor.status import Status
from characteranimator.window.first_start_check import needed_title
from characteranimator.window.first_start_page import step_page
from characteranimator.window.health_card import HealthCard
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.material.buttons import Look
from characteranimator.window.widgets import button, column, row, text

WIDEST = 840


class FixStep(QWidget):
    done = Signal()
    skipped = Signal()
    downloads_wanted = Signal()

    def __init__(self, monitor: HealthMonitor):
        super().__init__()
        self._monitor = monitor
        self._title = text("", "huge")
        self._hint = text("", "muted", wrap=True)
        self._next = button("Continue", self.done.emit, Look.FILLED)
        self._cards = {item.key: HealthCard(item, monitor) for item in HEALTH_ITEMS}
        self._groups: list[tuple[QLabel, list[HealthCard]]] = [
            (
                text(title, "section"),
                [self._cards[item.key] for item in HEALTH_ITEMS if item.required is required],
            )
            for title, required in (("Needed", True), ("Optional", False))
        ]
        body = column()
        for title, cards in self._groups:
            for part in (title, *cards):
                body.addWidget(part)
        body.addStretch(1)
        actions = row(
            button("Look around first", self.skipped.emit, Look.TEXT),
            button("Back to the downloads", self.downloads_wanted.emit, Look.TEXT),
            self._hint,
            self._next,
        )
        actions.setStretch(2, 1)
        note = text(
            "Most of these can be downloaded one step back. If you already have an item, press "
            "Browse and show the app where it is.",
            "muted",
            wrap=True,
        )
        self.setLayout(step_page(self._title, note, body, actions, WIDEST))
        monitor.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        """Only once everything is looked at, so that no card comes and goes meanwhile."""
        if self._monitor.is_checking:
            return
        for report in self._monitor.reports:
            self._cards[report.item.key].setVisible(report.status is not Status.READY)
        for title, cards in self._groups:
            title.setVisible(any(not card.isHidden() for card in cards))
        blockers = self._monitor.blockers
        self._title.setText(needed_title(self._monitor))
        names = " and ".join(report.item.title for report in blockers)
        self._hint.setText(f"Continue turns on when this is ready: {names}" if blockers else "")
        self._next.setEnabled(not blockers)
