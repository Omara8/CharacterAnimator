"""The hotkeys of one kind under their heading, each on a line with its keys."""

from collections.abc import Collection
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Signal
from PySide6.QtGui import QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from characteranimator.app.hotkey_settings import Hotkey
from characteranimator.app.hotkeys import Known, full_name, is_fixed, is_gone
from characteranimator.app.key_names import Keys, read_keys
from characteranimator.window.keys_field import KeysField
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Button
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.painting import rounded, smooth_painter, tint
from characteranimator.window.material.scheme import Corner
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, empty, row, text

GONE, TWICE, TAKEN = "No longer there", "Used twice", "Used by another program"


@dataclass(frozen=True)
class KeyFaults:
    """Keys that do not work as they should."""

    taken: Collection[str] = ()
    twice: Collection[Keys] = ()

    def of(self, words: str | None) -> str:
        keys = read_keys(words)
        if keys is None:
            return ""
        if keys in self.twice:
            return TWICE
        return TAKEN if str(keys) in self.taken else ""


class FaultChip(StatusChip):
    """Only there while something is wrong."""

    def __init__(self):
        super().__init__("", Tone.WARNING)
        self.hide()

    def tell(self, fault: str) -> None:
        self.show_words(fault, Tone.WARNING)
        self.setVisible(bool(fault))


class HotkeyLine(QWidget):
    def __init__(self, hotkey: Hotkey, known: Known):
        super().__init__()
        self.hotkey = hotkey
        name = full_name(hotkey, known)
        self.setAccessibleName(name)
        self._is_gone = is_gone(hotkey, known)
        self._faults = KeyFaults()
        self._chip = FaultChip()
        self.field = KeysField(name, "Take the keys away" if is_fixed(hotkey) else f"Remove {name}")
        self.field.show_keys(hotkey.keys)
        self.field.listening.connect(lambda _on: self._show_fault())
        self._advice = text("", "faint", wrap=True)
        self._advice.hide()
        self.field.advice.connect(self.advise)
        line = row(text(name, wrap=True), self._chip, self.field)
        line.setStretch(0, 1)
        layout = column(gap=0)
        layout.addLayout(line)
        layout.addWidget(self._advice)
        layout.setContentsMargins(0, 3, 0, 3)
        self.setLayout(layout)

    def advise(self, words: str) -> None:
        self._advice.setText(words)
        self._advice.setVisible(bool(words))

    def show_faults(self, faults: KeyFaults) -> None:
        self._faults = faults
        self._show_fault()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        if self.field.is_listening:
            area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            painter.strokePath(rounded(area, Corner.SMALL), QPen(tint(scheme.PRIMARY, 1), 2))
        else:
            painter.fillRect(0, 0, self.width(), 1, tint(scheme.OUTLINE_VARIANT, 1))

    def _show_fault(self) -> None:
        """Out of the way while other keys are being pressed."""
        side = 12 if self.field.is_listening else 0
        self.layout().setContentsMargins(side, 3, side, 3)
        fault = GONE if self._is_gone else self._faults.of(self.hotkey.keys)
        self._chip.tell("" if self.field.is_listening else fault)
        self.update()


class HotkeyGroup(Card):
    keys_wanted = Signal(object, str)  # the line, and its new keys
    clearing_wanted = Signal(object)  # the line
    listening = Signal(bool)

    def __init__(self, title: str, add: Button | None = None):
        self.lines: list[HotkeyLine] = []
        self._list = column(gap=0)
        heading = row(text(title, "heading"), None)
        if add:
            heading.addWidget(add)
        layout = column(gap=8)
        layout.addLayout(heading)
        layout.addLayout(self._list)
        super().__init__(layout)

    def show_hotkeys(self, hotkeys: list[Hotkey], known: Known) -> None:
        empty(self._list)
        self.lines = [self._line(hotkey, known) for hotkey in hotkeys]
        for line in self.lines:
            self._list.addWidget(line)

    def show_faults(self, faults: KeyFaults) -> None:
        for line in self.lines:
            line.show_faults(faults)

    def _line(self, hotkey: Hotkey, known: Known) -> HotkeyLine:
        line = HotkeyLine(hotkey, known)
        line.field.pressed.connect(lambda keys: self.keys_wanted.emit(line, keys))
        line.field.cleared.connect(lambda: self.clearing_wanted.emit(line))
        line.field.listening.connect(self.listening)
        return line
