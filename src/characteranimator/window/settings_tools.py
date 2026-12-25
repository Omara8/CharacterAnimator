"""Settings: where the other programs are that the app uses."""

from PySide6.QtWidgets import QWidget

from characteranimator.app.health import HEALTH_ITEMS, HealthItem, HealthReport
from characteranimator.app.settings_store import SettingsStore
from characteranimator.window.health_actions import browse_for, look_of
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.list_item import ListItem
from characteranimator.window.settings_parts import SettingsSaver, card, fill_page
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import breakable, button

TOOLS = [item for item in HEALTH_ITEMS if item.place and item.place.setting.startswith("tools.")]


class ToolsSection(QWidget):
    def __init__(self, settings: SettingsStore, saver: SettingsSaver, monitor: HealthMonitor):
        super().__init__()
        self._rows = {item.key: ToolRow(item, settings, saver, monitor) for item in TOOLS}
        fill_page(
            self,
            card(
                "Where the programs are",
                "The app finds these by itself. Choose a place only if it found the wrong one.",
                *self._rows.values(),
            ),
        )
        monitor.checking.connect(self._show_checking)
        monitor.changed.connect(self._show_report)
        for report in monitor.reports:
            self._show_report(report)

    def _show_checking(self, key: str) -> None:
        if key in self._rows:
            self._rows[key].show_checking()

    def _show_report(self, report: HealthReport) -> None:
        if report.item.key in self._rows:
            self._rows[report.item.key].show_report(report)


class ToolRow(ListItem):
    """One program: where it is, whether it works, and the ways to choose another one."""

    def __init__(
        self,
        item: HealthItem,
        settings: SettingsStore,
        saver: SettingsSaver,
        monitor: HealthMonitor,
    ):
        chip = StatusChip("Waiting", Tone.QUIET)
        forget = button("Find it for me", self._forget, Look.TEXT)
        browse = button("Browse…", self._browse)
        super().__init__(item.title, trailing=[chip, forget, browse])
        self.layout().setContentsMargins(0, 0, 0, 0)  # the card around it has its own
        self._item = item
        self._settings = settings
        self._saver = saver
        self._monitor = monitor
        self._chip = chip
        self._forget_button = forget
        browse.setAccessibleName(f"Browse for {item.title}")
        self._show_choice()
        saver.settled.connect(self._show_choice)

    def show_checking(self) -> None:
        self._chip.show_words("Checking", Tone.ACTIVE)

    def show_report(self, report: HealthReport) -> None:
        self._chip.show_words(*look_of(report))
        place = report.found or report.problem or report.fix
        self.set_words(self._item.title, breakable(place))
        self._show_choice()

    def _show_choice(self) -> None:
        chosen = self._settings.value(self._item.place.setting)
        self._forget_button.setVisible(bool(chosen))

    def _browse(self) -> None:
        browse_for(self._item, self._monitor, self)

    def _forget(self) -> None:
        self._saver.run(self._reset)
        self._monitor.check(self._item)

    def _reset(self) -> None:
        for setting in (self._item.place.setting, *self._item.place.companions):
            self._settings.reset(setting)
