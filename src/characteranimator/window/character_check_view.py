"""Shows what a new .glb file can and cannot do, before it joins the characters."""

from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.core.finding import Finding
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.fields import TextField
from characteranimator.window.material.list_item import ListItem
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.pictures import image_of
from characteranimator.window.portrait_picture import PortraitPicture
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import breakable, button, column, empty, row, text

MEGABYTE = 1024**2
PORTRAIT_HEIGHT = 260
LEFT_WIDTH = 300
WIDEST_LIST = 840


@dataclass(frozen=True)
class NewCharacter:
    file: Path
    findings: list[Finding]
    portrait: Image.Image | None  # None when the file cannot be used

    @property
    def usable(self) -> bool:
        return self.portrait is not None


class CharacterCheckView(QWidget):
    another = Signal()
    cancelled = Signal()
    accepted = Signal(Path, str, bool)  # the file, its name, whether to use it from now on

    def __init__(self):
        super().__init__()
        self._new: NewCharacter | None = None
        self._portrait = PortraitPicture(PORTRAIT_HEIGHT)
        self._name = TextField("Name")
        self._name.line.textChanged.connect(self._name_changed)
        self._file = text("", "path", wrap=True)
        self._title = text("", "title", wrap=True)
        self._lines = column(gap=0)
        self._another = button("Choose another file", self.another.emit)
        self._add = button("Add only", lambda: self._accept(use=False), Look.TONAL)
        self._add_and_use = button("Add and use", lambda: self._accept(use=True), Look.FILLED)
        left = Card(column(self._portrait, self._name, self._file, gap=12))
        left.setFixedWidth(LEFT_WIDTH)
        middle = row(gap=16)
        middle.addLayout(column(left, None))
        middle.addWidget(self._findings(), 1)
        layout = column(self._title, gap=16)
        layout.addLayout(middle, 1)
        cancel = button("Cancel", self.cancelled.emit, Look.TEXT)
        layout.addLayout(row(cancel, None, self._another, self._add, self._add_and_use))
        self.setLayout(layout)

    def show_character(self, new: NewCharacter) -> None:
        self._new = new
        self._name.set_text(new.file.stem)
        size = new.file.stat().st_size / MEGABYTE
        self._file.setText(f"{breakable(new.file.name)}, {size:.0f} MB")
        self._title.setText(_title(new))
        if new.portrait:
            self._portrait.show_fitted(self._portrait.fitter()(image_of(new.portrait)))
        else:
            self._portrait.show_failure()
        self._remove_lines()
        for finding in sorted(new.findings, key=lambda each: each.level != "error"):
            self._lines.addWidget(_line(finding))
        if not new.findings:
            self._lines.addWidget(
                ListItem("Nothing to improve", trailing=[StatusChip("Good", Tone.GOOD)])
            )
        self._name.setEnabled(new.usable)
        self._add.setVisible(new.usable)
        self._add_and_use.setVisible(new.usable)
        self._another.set_look(Look.OUTLINED if new.usable else Look.FILLED)
        self._name_changed()

    def _remove_lines(self) -> None:
        for place in range(self._lines.count()):
            self._lines.itemAt(place).widget().hide()  # it is only thrown away a moment later
        empty(self._lines)

    def _findings(self) -> ScrollArea:
        card = Card(self._lines)
        self._lines.setContentsMargins(0, 8, 0, 8)
        card.setMaximumWidth(WIDEST_LIST)
        promise = text("Your file is only read, never changed.", "muted", wrap=True)
        return ScrollArea(column(card, promise, None, gap=12))

    def _name_changed(self) -> None:
        ready = self._new is not None and self._new.usable and bool(self._name.text().strip())
        self._add.setEnabled(ready)
        self._add_and_use.setEnabled(ready)

    def _accept(self, use: bool) -> None:
        self.accepted.emit(self._new.file, self._name.text().strip(), use)


def _title(new: NewCharacter) -> str:
    if not new.usable:
        return "This file cannot be used"
    if not new.findings:
        return "This character can do everything"
    count = len(new.findings)
    things = "1 thing" if count == 1 else f"{count} things"
    return f"You can use this character, but {things} could be better"


def _line(finding: Finding) -> ListItem:
    is_error = finding.level == "error"
    words, tone = ("Problem", Tone.BAD) if is_error else ("Could be better", Tone.WARNING)
    return ListItem(finding.message, finding.fix, trailing=[StatusChip(words, tone)])
