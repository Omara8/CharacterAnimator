"""One thing that can be downloaded during the first start, with a switch to choose it."""

from PySide6.QtCore import Signal

from characteranimator.downloads.items import ItemStatus
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.list_item import ListItem
from characteranimator.window.material.switch import Switch
from characteranimator.window.models_words import is_here, size_words, state_look
from characteranimator.window.widgets import text


class GetLine(ListItem):
    chosen = Signal(object, bool)  # the Item, and whether the user wants it

    def __init__(self, status: ItemStatus):
        item = status.item
        chip = StatusChip(*state_look(status))
        size, switch = text(size_words(item.download_bytes), "name"), Switch()
        super().__init__(item.name, trailing=[chip, size, switch])
        self._chip, self._size, self._switch = chip, size, switch
        switch.setAccessibleName(f"Download {item.name}")
        switch.clicked.connect(lambda wanted: self.chosen.emit(item, wanted))

    def show_state(self, status: ItemStatus, chosen: bool, comes_along: bool) -> None:
        """`comes_along`: it is downloaded, because it is chosen or because another needs it."""
        item, here = status.item, is_here(status)
        parts = [item.purpose]
        if item.needs_agreement:
            parts.append(item.licence)
        if comes_along and not chosen:
            parts.append("Needed by something you chose.")
        self.set_words(item.name, "\n".join(parts))
        self._chip.show_words(*state_look(status))
        self._size.setVisible(not here)
        self._switch.setVisible(not here)
        self._switch.setChecked(comes_along)
        self._switch.setEnabled(chosen or not comes_along)
