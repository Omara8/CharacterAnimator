"""The Health Check screen: everything the app needs, what was found, and how to fix the rest."""

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLayout, QVBoxLayout, QWidget

from characteranimator.app.health import HEALTH_ITEMS, report_text
from characteranimator.window.health_card import HealthCard
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.widgets import button, column, row, text

WIDEST = 840


class HealthPage(QWidget):
    def __init__(self, monitor: HealthMonitor):
        super().__init__()
        self.setProperty("role", "page")
        self._monitor = monitor
        self._cards = {item.key: HealthCard(item, monitor) for item in HEALTH_ITEMS}
        self._message = Snackbar(self)
        top = row(
            text("What was found and, if something is wrong, how to fix it.", "muted", wrap=True),
            button("Copy report", self._copy_report, Look.TEXT, Drawing.COPY),
            button("Re-check all", monitor.check_all, Look.FILLED, Drawing.AGAIN),
        )
        top.setStretch(0, 1)
        needed = [self._cards[item.key] for item in HEALTH_ITEMS if item.required]
        optional = [self._cards[item.key] for item in HEALTH_ITEMS if not item.required]
        groups = column(text("Needed", "section"), *needed, gap=8)
        groups.addSpacing(16)
        for part in (text("Optional", "section"), *optional):
            groups.addWidget(part)
        groups.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 8, 16, 0)
        layout.setSpacing(16)
        layout.addLayout(_readable(top))
        layout.addWidget(ScrollArea(_readable(groups)), 1)

    def _copy_report(self) -> None:
        QGuiApplication.clipboard().setText(report_text(self._monitor.reports))
        self._message.say("The report is copied")


def _readable(content: QLayout) -> QLayout:
    """At the left, never wider than is easy to read."""
    inside = QWidget()
    inside.setMaximumWidth(WIDEST)
    inside.setLayout(content)
    line = row(inside, None)
    line.setStretch(0, 100)
    return line
