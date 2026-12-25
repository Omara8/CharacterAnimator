"""Settings: one thing that can be downloaded, with what can be done with it now."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QPushButton

from characteranimator.downloads.items import Item, ItemStatus, State
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.models_words import download_words, is_here, size_words, state_look
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row, text


class ModelCard(Card):
    """Every signal carries the ItemStatus on show."""

    download_wanted = Signal(object)  # also to continue a download, and to update
    check_wanted = Signal(object)
    delete_wanted = Signal(object)
    use_wanted = Signal(object)

    def __init__(self, status: ItemStatus):
        item = status.item
        words = column(text(item.purpose, "muted", wrap=True), gap=4)
        super().__init__(words)
        self._status = status
        self._chip = StatusChip(*state_look(status))
        self._size = text("", "muted", wrap=True)
        self._along = text("", "muted", wrap=True)
        self._note = text("", wrap=True)
        self._get = button("", lambda: self.download_wanted.emit(self._status), Look.TONAL)
        self._check = button(
            "Check", lambda: self.check_wanted.emit(self._status), Look.TEXT, Drawing.PULSE
        )
        self._delete = button(
            "Delete…", lambda: self.delete_wanted.emit(self._status), Look.TEXT, Drawing.TRASH
        )
        self._use = button("Use this one", lambda: self.use_wanted.emit(self._status), Look.TONAL)
        self._use.setAccessibleName(f"Use {item.name}")
        self._use.hide()
        self._in_use = StatusChip("In use", Tone.GOOD)
        self._in_use.hide()
        self._check.setAccessibleName(f"Check {item.name}")
        self._delete.setAccessibleName(f"Delete {item.name}")
        words.insertLayout(0, row(text(item.name, "heading"), None, self._in_use, self._chip))
        licence = text(item.licence, "muted", wrap=True)
        for part in (self._size, licence, self._along, self._note):
            words.addWidget(part)
        words.addSpacing(8)
        words.addLayout(row(*self._all_buttons, None, gap=8))

    @property
    def buttons(self) -> dict[str, QPushButton]:
        """Those that can be used in the present state, by their words."""
        return {each.text(): each for each in self._all_buttons if not each.isHidden()}

    @property
    def _all_buttons(self) -> tuple[QPushButton, ...]:
        return self._get, self._use, self._check, self._delete

    def show_use(self, in_use: bool, can_use: bool) -> None:
        """`can_use`: it is one of several that do the same, and is ready."""
        self._in_use.setVisible(in_use)
        self._use.setVisible(can_use and not in_use)

    def show_status(self, status: ItemStatus, getting: list[Item], busy: bool) -> None:
        """`getting` is what a download would bring: this item and whatever it needs."""
        self._status = status
        item, state = status.item, status.state
        self._chip.show_words(*state_look(status))
        disk = size_words(item.disk_bytes)
        if is_here(status):
            self._size.setText(f"Uses {disk} on the drive.")
        else:
            download = size_words(item.download_bytes)
            self._size.setText(f"{download} to download, {disk} on the drive.")
        others = [each.name for each in getting if each.id != item.id]
        _show(self._along, f"Also downloads: {' and '.join(others)}." if others else "")
        _show(self._note, status.note)
        self._get.setText(_get_words(state, getting))
        self._get.setAccessibleName(f"{self._get.text()}: {item.name}")
        self._get.setVisible(state is not State.READY)
        self._check.setVisible(state is not State.MISSING)
        self._delete.setVisible(state is not State.MISSING)
        for each in self._all_buttons:
            each.setEnabled(not busy)


def _get_words(state: State, getting: list[Item]) -> str:
    size = size_words(sum(item.download_bytes for item in getting))
    if state is State.UPDATE:
        return f"Update, {size}"
    if state is State.INCOMPLETE:
        return f"Continue, up to {size}"
    return download_words(getting)


def _show(label: QLabel, words: str) -> None:
    label.setText(words)
    label.setVisible(bool(words))
