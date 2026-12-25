"""The pictures chosen for a new puppet, one line each."""

from pathlib import Path

from PySide6.QtCore import Signal

from characteranimator.app.puppet_parts import COMMON_PARTS, Part
from characteranimator.app.puppet_pictures import PuppetPicture
from characteranimator.window.material.card import Card
from characteranimator.window.puppet_picture_row import PictureRow
from characteranimator.window.widgets import column


class PictureList(Card):
    changed = Signal()  # a picture came or went, or shows another part

    def __init__(self):
        super().__init__()
        self.rows: list[PictureRow] = []
        self._lines = column(gap=0)
        self._lines.setContentsMargins(0, 8, 0, 8)
        self.setLayout(self._lines)

    @property
    def files(self) -> set[Path]:
        return {each.picture.file for each in self.rows}

    @property
    def chosen(self) -> dict[PuppetPicture, Part]:
        """The pictures that are used, with the part each one shows."""
        return {each.picture: each.part for each in self.rows if each.part}

    def add(self, pictures: list[PuppetPicture]) -> None:
        parts = self._parts_with({picture.suggested for picture in pictures})
        for picture in pictures:
            line = PictureRow(picture, parts)
            line.changed.connect(self.changed)
            line.removed.connect(lambda line=line: self._remove(line))
            self._lines.addWidget(line)
            self.rows.append(line)
        self._offer(parts)
        self.changed.emit()

    def clear(self) -> None:
        for line in self.rows:
            line.hide()  # it is only thrown away a moment later
            line.deleteLater()
        self.rows = []
        self.changed.emit()

    def _remove(self, gone: PictureRow) -> None:
        self.rows.remove(gone)
        gone.hide()
        gone.deleteLater()
        self._offer(self._parts_with(set()))
        self.changed.emit()

    def _offer(self, parts: list[Part]) -> None:
        for line in self.rows:
            line.offer(parts)

    def _parts_with(self, new: set[Part | None]) -> list[Part]:
        """The usual parts, then the moods and hand shapes that file names brought in."""
        named = {part for each in self.rows for part in (each.picture.suggested, each.part)}
        others = (named | new) - {None, *COMMON_PARTS}
        return [*COMMON_PARTS, *sorted(others, key=lambda part: part.title)]
