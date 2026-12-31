"""The list of characters, or the invitation to add the first one."""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import Character
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.window.card_grid import CardGrid
from characteranimator.window.character_adding import MODEL_SUFFIX, model_drop
from characteranimator.window.character_card import CharacterCard
from characteranimator.window.drop_veil import DropVeil
from characteranimator.window.file_drop import FileDrop
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.fields import SearchField
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.widgets import button, column, row, text

NARROWEST_CARD = 220
GAP = 16
INVITE_HEIGHT = 320
INVITE_WIDTH = 840
WIDEST_SEARCH = 360


class CharacterList(QWidget):
    add = Signal()
    browse = Signal()
    dropped = Signal(Path)
    make_puppet = Signal()
    guide = Signal()
    deleted = Signal()
    voice_picked = Signal(Character, object)  # the id of a voice, or None
    rename = Signal(Character)
    remove = Signal(Character)
    edit_joints = Signal(Character)

    def __init__(self, voices: VoiceLibrary, characters_with: Callable[[str], list[Character]]):
        """`characters_with` gives those whose default voice is the one with that id."""
        super().__init__()
        self._voices = voices
        self._characters_with = characters_with
        self._shown: list[tuple[Character, int]] | None = None
        self._cards: dict[str, CharacterCard] = {}
        self.grid = CardGrid(NARROWEST_CARD, GAP)
        self._drop = self._drop_place()
        self._search = SearchField("Search your characters")
        self._search.setMaximumWidth(WIDEST_SEARCH)
        self._search.changed.connect(lambda _words: self._filter())
        self._none_found = text("No character has that in its name", "muted")
        cards = column(self._none_found, gap=16)
        cards.addLayout(self.grid)
        guide = button("How to make your own character", self.guide.emit, Look.TEXT)
        cards.addLayout(row(guide, None))
        cards.addStretch(1)
        self._everyone = ScrollArea(cards)
        self._invitation = self._invite()
        self._add = button("Add a character", self.add.emit, Look.FILLED, Drawing.PLUS)
        layout = column(gap=16)
        deleted = button("Deleted", self.deleted.emit, Look.TEXT, Drawing.TRASH)
        top = row(self._search, None, deleted, self._add, gap=8)
        top.setStretch(0, 1)
        layout.addLayout(top)
        layout.addWidget(self._everyone, 1)
        layout.addWidget(self._invitation, 1)
        self.setLayout(layout)
        veil = DropVeil(self, "Drop the file to add this character", _models_in)
        veil.dropped.connect(lambda files: self.dropped.emit(files[0]))

    def show_characters(
        self, characters: Sequence[Character], videos: Mapping[str, Sequence[str]]
    ) -> None:
        """`videos` are the names of the videos each character is in, by its id."""
        shown = [(character, len(videos.get(character.id, ()))) for character in characters]
        if shown == self._shown:
            return
        self._shown = shown
        for gone in self._cards.keys() - {character.id for character in characters}:
            card = self._cards.pop(gone)
            card.hide()  # it is only thrown away a moment later
            card.deleteLater()
        for character, video_count in shown:
            if card := self._cards.get(character.id):
                card.show_character(character, video_count)
            else:
                self._cards[character.id] = self._card(character, video_count)
        self._filter()
        self._everyone.setVisible(bool(characters))
        self._add.setVisible(bool(characters))
        self._search.setVisible(bool(characters))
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

    def _filter(self) -> None:
        """Show the cards with the searched words in their name, and the place for a new one."""
        wanted = self._search.text().strip().casefold()
        found = [
            self._cards[character.id]
            for character, _count in self._shown or ()
            if wanted in character.name.casefold()
        ]
        self.grid.set_cards([*found, self._drop])
        for card in self._cards.values():
            card.setVisible(card in found)
        self._none_found.setVisible(not found)

    def _card(self, character: Character, video_count: int) -> CharacterCard:
        card = CharacterCard(character, video_count, self._voices, self._characters_with)
        card.voice_picked.connect(lambda voice: self.voice_picked.emit(card.character, voice))
        for name in ("rename", "remove", "edit_joints"):
            asked = getattr(self, name)
            getattr(card, name).connect(lambda asked=asked, card=card: asked.emit(card.character))
        return card

    def _drop_place(self) -> FileDrop:
        drop = FileDrop(
            (MODEL_SUFFIX,),
            "Drop a .glb here",
            "It is checked before it is added",
            button("Browse…", self.browse.emit, Look.TEXT),
        )
        drop.dropped.connect(self.dropped)
        return drop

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
