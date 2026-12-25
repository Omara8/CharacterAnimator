"""Who appears in the video. Someone new can be added right here."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.portraits import Portraits
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.videos import VideoLibrary
from characteranimator.window.add_here import AddHere
from characteranimator.window.background import Background
from characteranimator.window.character_picker import CharacterPicker
from characteranimator.window.folding import Fold
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.settings_parts import card, fill_page
from characteranimator.window.widgets import button, column, row


class CharacterTab(QWidget):
    changed = Signal()
    puppet_wanted = Signal()  # it is made on the Characters screen

    def __init__(
        self,
        videos: VideoLibrary,
        choices: VideoChoices,
        characters: CharacterLibrary,
        settings: SettingsStore,
        portraits: Portraits,
        background: Background,
    ):
        super().__init__()
        self._videos = videos
        self._choices = choices
        self._characters = characters
        self._settings = settings
        self._portraits = portraits
        self._background = background
        self._video = ""
        self._wants_another = False
        self._picker = CharacterPicker()
        self._picker.picked.connect(self._pick)
        self._another = button("Add another", self._ask_another, Look.TEXT, Drawing.PLUS)
        more = row(self._another, None)
        self._choosing = Fold(card("Who is in this video?", "", self._picker, more))
        self._add = AddHere(characters, background)
        self._add.added.connect(self._use_new)
        self._add.puppet_wanted.connect(self.puppet_wanted)
        self._adding = Fold(card("Add a character", "", self._add), gap=12)
        both = QWidget()
        both.setLayout(column(self._choosing, self._adding, gap=0))
        fill_page(self, both)

    def open_video(self, video: str) -> None:
        self._video = video
        self._wants_another = False
        self._refresh()

    def _refresh(self) -> None:
        characters = self._characters.all()
        self._picker.show_choice(characters, self._choices.character(self._video))
        self._choosing.set_open(bool(characters))
        self._adding.set_open(self._wants_another or not characters)
        self._another.setVisible(not self._wants_another)

    def _pick(self, character: str) -> None:
        self._videos.choose_character(self._video, character)
        self._refresh()
        self.changed.emit()

    def _ask_another(self) -> None:
        self._wants_another = True
        self._refresh()

    def _use_new(self, character: Character) -> None:
        """The first one also becomes the character of new videos."""
        if not self._settings.effective().puppet:
            self._settings.change("puppet", character.id)
        self._wants_another = False
        self._pick(character.id)
        self._background.run(
            lambda: self._portraits.of(character),
            lambda _file: self._refresh(),
            lambda _error: None,
        )
