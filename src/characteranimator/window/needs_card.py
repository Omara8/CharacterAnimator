"""What must be added before a video can be made, with a button to the place for each."""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.video_needs import Need, Step
from characteranimator.window.get_here import GetHere, needed_for_videos
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.list_item import ListItem
from characteranimator.window.models_work import ModelWork
from characteranimator.window.settings_parts import card
from characteranimator.window.widgets import button, column, empty, sign


class NeedsCard(QWidget):
    step_wanted = Signal(object)  # the Step to open
    changed = Signal()  # whether anything is needed may be different now

    def __init__(self, find_needs: Callable[[str], list[Need]], work: ModelWork):
        super().__init__()
        self._find_needs = find_needs
        self._video = ""
        self._needs: list[Need] = []
        self._lines = column(gap=0)
        self._list = card("Almost there", "This video still needs:", self._lines)
        self._get = GetHere(
            work,
            needed_for_videos,
            "Get what every video needs",
            "Downloaded once. Then the app works without the internet.",
        )
        self.setLayout(column(self._list, self._get, gap=12))
        work.changed.connect(self._look_again)
        self.hide()

    @property
    def is_clear(self) -> bool:
        return not self._needs and not self._get.is_needed

    @property
    def words(self) -> list[str]:
        return [need.words for need in self._needs]

    def open_video(self, video: str) -> None:
        self._video = video
        self._needs = self._find_needs(video)
        empty(self._lines)
        for need in self._needs:
            self._lines.addWidget(self._line(need))
        self._list.setVisible(bool(self._needs))
        self._get.refresh()
        self.setVisible(not self.is_clear)

    def _look_again(self) -> None:
        if self._video:
            self.open_video(self._video)
            self.changed.emit()

    def _line(self, need: Need) -> QWidget:
        go = button(f"Go to {need.step.value}", lambda: self._ask(need.step), Look.TONAL)
        return ListItem(need.words, leading=sign(Drawing.DASH_RING), trailing=[go])

    def _ask(self, step: Step) -> None:
        self.step_wanted.emit(step)
