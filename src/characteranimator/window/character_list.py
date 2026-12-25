"""The list of characters, or the invitation to add the first one."""

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import Character
from characteranimator.window.card_grid import CardGrid
from characteranimator.window.character_adding import MODEL_SUFFIX, model_drop
from characteranimator.window.character_card import CharacterCard
from characteranimator.window.drop_veil import DropVeil
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.widgets import button, column, row, text

NARROWEST_CARD = 220
GAP = 16
INVITE_HEIGHT = 320
INVITE_WIDTH = 840


class CharacterList(QWidget):
    add = Signal()
    browse = Signal()
    dropped = Signal(Path)
    make_puppet = Signal()
    guide = Signal()
    deleted = Signal()
    use = Signal(Character)
    rename = Signal(Character)
    remove = Signal(Character)
    edit_joints = Signal(Character)

    def __init__(self):
        super().__init__()
        self._shown: list[tuple[Character, bool]] | None = None
        self._cards: dict[str, CharacterCard] = {}
        self.grid = CardGrid(NARROWEST_CARD, GAP)
        cards = column()
        cards.addLayout(self.grid)
        cards.addStretch(1)
        self._everyone = ScrollArea(cards)
        self._invitation = self._invite()
        self._add = button("Add a character", self.add.emit, Look.FILLED, Drawing.PLUS)
        layout = column(gap=16)
        layout.addLayout(
            row(
                None,
                button("How to make your own character", self.guide.emit, Look.TEXT),
                button("Deleted", self.deleted.emit, Look.TEXT),
                self._add,
                gap=4,
            )
        )
        layout.addWidget(self._everyone, 1)
        layout.addWidget(self._invitation, 1)
        self.setLayout(layout)
        veil = DropVeil(self, "Drop the file to add this character", _models_in)
        veil.dropped.connect(lambda files: self.dropped.emit(files[0]))

    def show_characters(self, characters: Sequence[Character], current: str | None) -> None:
        shown = [(character, character.id == current) for character in characters]
        if shown == self._shown:
            return
        self._shown = shown
        for gone in self._cards.keys() - {character.id for character in characters}:
            card = self._cards.pop(gone)
            card.hide()  # it is only thrown away a moment later
            card.deleteLater()
        for character, in_use in shown:
            if card := self._cards.get(character.id):
                card.show_character(character, in_use)
            else:
                self._cards[character.id] = self._card(character, in_use)
        self.grid.set_cards([self._cards[character.id] for character in characters])
        self._everyone.setVisible(bool(characters))
        self._add.setVisible(bool(characters))
        self._invitation.setVisible(not characters)

    def card(self, character_id: str) -> CharacterCard | None:
        """Nothing when it has left the list meanwhile."""
        return self._cards.get(character_id)

    def show_portrait(self, character_id: str, picture: QImage | None) -> None:
        """None when it could not be drawn."""
        card = self.card(character_id)
        if card and picture:
            card.portrait.show_fitted(picture)
        elif card:
            card.portrait.show_failure()

    def _card(self, character: Character, in_use: bool) -> CharacterCard:
        card = CharacterCard(character, in_use)
        for name in ("use", "rename", "remove", "edit_joints"):
            asked = getattr(self, name)
            getattr(card, name).connect(lambda asked=asked, card=card: asked.emit(card.character))
        return card

    def _invite(self) -> QWidget:
        drop = model_drop(self.browse.emit)
        drop.setFixedHeight(INVITE_HEIGHT)
        drop.dropped.connect(self.dropped)
        other = row(
            None,
            text("No 3D file?", "muted"),
            button("Make a 2D puppet", self.make_puppet.emit, Look.TONAL),
            None,
        )
        inside = QWidget()
        inside.setMaximumWidth(INVITE_WIDTH)
        layout = column(drop, gap=16)
        layout.addLayout(other)
        inside.setLayout(layout)
        result = QWidget()
        outside = column()
        outside.addWidget(inside, 0, Qt.AlignmentFlag.AlignTop)
        outside.addStretch(1)
        result.setLayout(outside)
        return result


def _models_in(paths: list[Path]) -> list[Path]:
    """One file at a time, because each one is looked at before it is added."""
    fits = len(paths) == 1 and paths[0].suffix.lower() == MODEL_SUFFIX
    return paths if fits else []
