"""Holds the latest health results and tells every screen when one changes."""

from pathlib import Path

from PySide6.QtCore import QObject, Signal

from characteranimator import ai_folder
from characteranimator.app.errors import AppError
from characteranimator.app.health import HEALTH_ITEMS, HealthItem, HealthReport, HealthService
from characteranimator.doctor.status import Status
from characteranimator.window.background import Background


class HealthMonitor(QObject):
    checking = Signal(str)  # the item's key
    changed = Signal(object)  # a HealthReport

    def __init__(self, service: HealthService, background: Background):
        super().__init__()
        self._service = service
        self._background = background
        self._reports: dict[str, HealthReport] = {}
        self._busy: set[str] = set()

    @property
    def reports(self) -> list[HealthReport]:
        """The results so far, in the order the items are shown."""
        return [self._reports[item.key] for item in HEALTH_ITEMS if item.key in self._reports]

    @property
    def blockers(self) -> list[HealthReport]:
        return [report for report in self.reports if report.blocks_videos]

    @property
    def is_checking(self) -> bool:
        return bool(self._busy)

    def check_all(self) -> None:
        for item in HEALTH_ITEMS:
            self.check(item)

    def check(self, item: HealthItem) -> None:
        if item.key in self._busy:
            return
        self._busy.add(item.key)
        self.checking.emit(item.key)
        self._background.run(
            lambda: self._service.check(item),
            self._keep,
            lambda error: self._keep(_unexpected(item, error)),
        )

    def use_place(self, item: HealthItem, chosen: Path) -> None:
        """Point the app at an item, then see whether it works from there."""
        try:
            self._service.use_place(item, chosen)
        except AppError as error:
            self._keep(_unexpected(item, error))
            return
        if item.place.setting == ai_folder.SETTING:
            self.check_all()  # the speech model is in there too
        else:
            self.check(item)

    def _keep(self, report: HealthReport) -> None:
        self._busy.discard(report.item.key)
        self._reports[report.item.key] = report
        self.changed.emit(report)


def _unexpected(item: HealthItem, error: Exception) -> HealthReport:
    return HealthReport(
        item,
        Status.NOT_FULLY_READY,
        problem=f"The check could not finish: {error}",
        fix=getattr(error, "fix", "") or "Press Re-check to try again.",
    )
