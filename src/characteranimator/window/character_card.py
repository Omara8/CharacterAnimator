"""One character in the list: its portrait, its name, its default voice, and what can be done."""

from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QContextMenuEvent

from characteranimator.app.characters import Character
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.character_kind import CharacterKind
from characteranimator.window.default_voice_choice import DefaultVoiceChoice
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.card import Card, words_label
from characteranimator.window.material.menu import Menu
from characteranimator.window.material.scheme import Type
from characteranimator.window.portrait_picture import PortraitPicture
from characteranimator.window.short_text import ShortText
from characteranimator.window.widgets import column, row

PORTRAIT_HEIGHT = 232
MARGIN = 12


class CharacterCard(Card):
    voice_picked = Signal(object)  # the id of a voice, or None
    rename = Signal()
    remove = Signal()
    edit_joints = Signal()  # only for 2D

    def __init__(
        self,
        character: Character,
        video_count: int,
        voices: VoiceLibrary,
        characters_with: Callable[[str], list[Character]],
    ):
        """`characters_with` gives those whose default voice is the one with that id."""
        super().__init__()
        self.portrait = PortraitPicture(PORTRAIT_HEIGHT)
        self.voice = DefaultVoiceChoice(character, voices, characters_with)
        self.voice.picked.connect(self.voice_picked)
        self._is_model = character.kind is CharacterKind.MODEL
        self._name = ShortText("", Type.TITLE_MEDIUM)
        self._about = ShortText("", Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT)
        self._problem = words_label("", Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT, wrap=True)
        self._more = IconButton(Drawing.MORE, "More")
        self._more.clicked.connect(self._open_menu_below)
        title = row(gap=8)
        title.addLayout(column(self._name, self._about, gap=2), 1)
        title.addWidget(self._more)
        layout = column(self.portrait, gap=12)
        layout.addLayout(title)
        layout.addWidget(self._problem)
        layout.addStretch(1)
        layout.addWidget(self.voice)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self.setLayout(layout)
        self.show_character(character, video_count)

    def show_character(self, character: Character, video_count: int) -> None:
        self.character = character
        self._name.set_words(character.name)
        kind = "3D" if self._is_model else "2D"
        self._about.set_words(f"{kind} · {_use_words(video_count)}")
        self._problem.setText(character.problem)
        self._problem.setVisible(bool(character.problem))
        self._more.setAccessibleName(f"More for {character.name}")
        self.voice.show_character(character)
        self.setAccessibleName(character.name)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        self._open_menu(event.globalPos())

    def _open_menu_below(self) -> None:
        self._open_menu(self._more.mapToGlobal(self._more.rect().bottomLeft()))

    def _open_menu(self, place: QPoint) -> None:
        menu = self._menu()
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(place)

    def _menu(self) -> Menu:
        menu = Menu(self)
        menu.add("Rename", Drawing.PENCIL, self.rename.emit)
        if not self._is_model:
            menu.add("Joints", Drawing.SLIDERS, self.edit_joints.emit)
        menu.add("Remove", Drawing.TRASH, self.remove.emit, danger=True)
        return menu


def _use_words(video_count: int) -> str:
    if not video_count:
        return "not used yet"
    return "used in 1 video" if video_count == 1 else f"used in {video_count} videos"
