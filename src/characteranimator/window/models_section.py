"""Settings: everything the app can download, with its size, its licence and what to do with it."""

from collections.abc import Callable

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.models_in_use import LISTENING, SPEAKING, ModelsInUse
from characteranimator.downloads.items import Item, ItemStatus, State
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.models_card import ModelCard
from characteranimator.window.models_progress import ProgressPanel
from characteranimator.window.models_questions import agrees_to_delete, agrees_to_limits
from characteranimator.window.models_words import disk_words, is_here, size_words
from characteranimator.window.models_work import ModelWork
from characteranimator.window.settings_parts import SettingsSaver, card, fill_page
from characteranimator.window.widgets import button, column, empty, row, text


class ModelsSection(QWidget):
    def __init__(
        self,
        work: ModelWork,
        saver: SettingsSaver,
        refuse_while_busy: Callable[[], None],
        in_use: ModelsInUse,
    ):
        """`refuse_while_busy` raises an AppError while a video is made."""
        super().__init__()
        self._work = work
        self._saver = saver
        self._refuse_while_busy = refuse_while_busy
        self._in_use = in_use
        self._cards: dict[str, ModelCard] = {}
        self._space = text("", "muted")
        self._updates = button(
            "Look for updates", self._look_for_updates, Look.TONAL, Drawing.AGAIN
        )
        self._lines = column(gap=12)
        lines = QWidget()
        lines.setLayout(self._lines)
        fill_page(
            self,
            card(
                "Models and helper programs",
                "They work on this PC, and are downloaded only when you ask. One model speaks and "
                "one listens: both are marked with In use.",
                row(self._space, None, self._updates),
                ProgressPanel(work),
            ),
            lines,
        )
        work.changed.connect(self.refresh)
        saver.settled.connect(self._show_use)
        self.refresh()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not event.spontaneous():
            self._show_use()
            if not self._work.statuses:
                self._work.refresh()

    def refresh(self) -> None:
        statuses, busy = self._work.statuses, self._work.is_working
        if [each.item.id for each in statuses] != list(self._cards):
            self._build(statuses)
        for each in statuses:
            self._cards[each.item.id].show_status(each, self._getting(each), busy)
        self._show_use()
        self._updates.setEnabled(not busy)
        free = self._work.free_bytes()
        unreachable = "The folder for AI models cannot be reached now."
        self._space.setText(unreachable if free is None else f"{size_words(free)} free.")

    def _show_use(self) -> None:
        in_use = self._in_use.now()
        for each in self._work.statuses:
            item_id = each.item.id
            can_use = item_id in SPEAKING | LISTENING and is_here(each)
            if card := self._cards.get(item_id):
                card.show_use(item_id in in_use, can_use)

    def _build(self, statuses: list[ItemStatus]) -> None:
        empty(self._lines)
        self._cards = {}
        for each in statuses:
            result = ModelCard(each)
            result.download_wanted.connect(self._download)
            result.check_wanted.connect(self._check)
            result.delete_wanted.connect(self._delete)
            result.use_wanted.connect(self._use)
            self._cards[each.item.id] = result
            self._lines.addWidget(result)

    def _getting(self, status: ItemStatus) -> list[Item]:
        """What a download of this one brings. A ready one brings nothing."""
        if status.state is State.READY:
            return []
        items = self._work.with_needs([status.item.id])
        return items if status.item in items else [*items, status.item]

    def _download(self, status: ItemStatus) -> None:
        def download() -> None:
            self._refuse_while_busy()
            getting = self._getting(status)
            self._refuse_without_room(getting)
            if is_here(status) or agrees_to_limits(status.item, self):
                self._work.install(getting)

        self._saver.run(download)

    def _use(self, status: ItemStatus) -> None:
        self._saver.run(lambda: self._in_use.use(status.item.id))

    def _check(self, status: ItemStatus) -> None:
        self._saver.run(lambda: self._work.check(status.item))

    def _delete(self, status: ItemStatus) -> None:
        def delete() -> None:
            self._refuse_while_busy()
            if agrees_to_delete(status.item, self._users_of(status.item), self):
                self._work.delete(status.item)

        self._saver.run(delete)

    def _look_for_updates(self) -> None:
        self._saver.run(self._work.look_for_updates)

    def _users_of(self, item: Item) -> list[Item]:
        """What is here and needs `item`."""
        return [
            each.item
            for each in self._work.statuses
            if is_here(each) and item.id in each.item.needs
        ]

    def _refuse_without_room(self, items: list[Item]) -> None:
        if not self._work.fits(items):
            raise AppError(
                f"There is not enough free space. This needs {disk_words(items)}",
                "Make room, or choose another place under 'Folder and size'",
            )
