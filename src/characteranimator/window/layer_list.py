"""The layers of a video below each other, to pick the one that is worked on."""

from dataclasses import dataclass

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout

from characteranimator.app.characters import Character
from characteranimator.window.faces import Face, Faces
from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.card import ClickCard
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.short_text import ShortText
from characteranimator.window.widgets import column, row

NARROWEST, WIDEST = 168, 290
FACE, SIGN = 40, 18
GAP = 4


@dataclass(frozen=True)
class LayerNote:
    """What the list says about one layer."""

    words: str
    is_ready: bool


class LayerList(ScrollArea):
    """One layer is always chosen while there are any."""

    picked = Signal(str)  # the id of a layer

    def __init__(self, faces: Faces):
        self._faces = faces
        self._lines: dict[str, LayerLine] = {}
        self._column = QVBoxLayout()
        self._column.setSpacing(GAP)
        content = column(gap=0)
        content.addLayout(self._column)
        content.addStretch(1)
        super().__init__(content)
        self.setMinimumWidth(NARROWEST)
        self.setMaximumWidth(WIDEST)

    @property
    def lines(self) -> dict[str, "LayerLine"]:
        """By the id of the layer."""
        return self._lines

    def show_layers(self, layers: list[tuple[str, str, Character | None, LayerNote]]) -> None:
        """The id, the name, the character and the note of each, in their order."""
        for gone in self._lines.keys() - {layer for layer, *_ in layers}:
            line = self._lines.pop(gone)
            line.hide()  # it is only thrown away a moment later
            line.deleteLater()
        for place, (layer, name, character, note) in enumerate(layers):
            if layer not in self._lines:
                self._lines[layer] = LayerLine()
                self._lines[layer].pressed.connect(lambda layer=layer: self.picked.emit(layer))
            line = self._lines[layer]
            if self._column.indexOf(line) != place:
                self._column.insertWidget(place, line)
            line.show_words(name, note)
            self._faces.show(character, line.face)

    def choose(self, layer: str) -> None:
        """Shows a layer as chosen, without telling anyone."""
        for each, line in self._lines.items():
            line.set_chosen(each == layer)


class LayerLine(ClickCard):
    def __init__(self):
        super().__init__()
        self.face = Face(FACE)
        self._name = ShortText("", Type.LABEL)
        self._note = ShortText("", Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT)
        self._sign = QLabel()
        layout = row(self.face, gap=12)
        layout.addLayout(column(None, self._name, self._note, None, gap=2), 1)
        layout.addWidget(self._sign)
        layout.setContentsMargins(12, 10, 12, 10)
        self.setLayout(layout)

    @property
    def note(self) -> str:
        return self._note.words

    def show_words(self, name: str, note: LayerNote) -> None:
        self._name.set_words(name)
        self._note.set_words(note.words)
        drawing, colour = (
            (Drawing.TICK_RING, scheme.ON_SUCCESS_CONTAINER)
            if note.is_ready
            else (Drawing.PENCIL, scheme.ON_WARNING_CONTAINER)
        )
        self._sign.setPixmap(picture(drawing, colour, SIGN))
        self.setAccessibleName(name)
        self.setAccessibleDescription(note.words)
