"""One layer of a video: who is in it, and with which voice, voice preset and look."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.default_voice import DefaultVoice
from characteranimator.app.sound_shape import sound_seconds
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.config import ViewSettings, VoiceSettings
from characteranimator.window.card_grid import CardGrid
from characteranimator.window.faces import Face
from characteranimator.window.icons import Drawing
from characteranimator.window.look_list import LookList
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.card import Card
from characteranimator.window.material.scheme import Type
from characteranimator.window.preset_list import PresetChoice
from characteranimator.window.settings_parts import ValueList
from characteranimator.window.short_text import ShortText
from characteranimator.window.video_line import length_words
from characteranimator.window.voice_choice import VoiceChoice
from characteranimator.window.widgets import column, row

FACE = 62
NARROWEST_LIST, GAP = 168, 12
NEW = ""  # stands for a character that is still to be added


class LayerCard(Card):
    character_picked = Signal(str)  # its id
    new_character_wanted = Signal()
    look_changed = Signal(dict)  # the new value of each setting, by dotted key
    copy_wanted = Signal()
    remove_wanted = Signal()

    def __init__(self, voices: VoiceLibrary, presets: PresetLibrary):
        super().__init__()
        self._voices = voices
        self.face = Face(FACE)
        self._character = ValueList({}, "Character")
        self._character.picked.connect(self._pick_character)
        self.voice = VoiceChoice(voices)
        self.preset = PresetChoice(presets)
        self._looks = LookList()
        self._looks.changed.connect(self.look_changed)
        self._script_name = ShortText("", Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT)
        self._copy = IconButton(Drawing.COPY, "Make a copy of this layer")
        self._copy.clicked.connect(self.copy_wanted)
        self._remove = IconButton(Drawing.TRASH, "Remove this layer")
        self._remove.clicked.connect(self.remove_wanted)
        lists = QWidget()
        choices = [self._character, self.voice, self.preset, self._looks]
        grid = CardGrid(NARROWEST_LIST, GAP, most=len(choices))
        lists.setLayout(grid)
        grid.set_cards(choices)
        layout = row(self.face, gap=16)
        layout.addLayout(column(lists, self._script_name, gap=6), 1)
        layout.addLayout(row(self._copy, self._remove, gap=0))
        self.setLayout(layout)
        layout.setContentsMargins(16, 12, 12, 12)

    def show_character(self, name: str, chosen: str | None, characters: dict[str, str]) -> None:
        """`name` is the one in the script, `characters` the names of all by their id."""
        self._character.offer({**characters, NEW: "Add a new character…"})
        if chosen:
            self._character.choose(chosen, f"{chosen} (no longer here)")
        else:
            self._character.setCurrentIndex(-1)
        self._script_name.set_words(f"Called “{name}” in the script")
        self._script_name.setVisible(name != characters.get(chosen))
        self._copy.setAccessibleName(f"Make a copy of the layer of {name}")
        self._remove.setAccessibleName(f"Remove the layer of {name}")

    def show_voice(
        self, voice: VoiceSettings, default: DefaultVoice | None, recording: Path | None
    ) -> None:
        if recording:
            self.voice.show_recording(f"Recording, {length_words(sound_seconds(recording))}")
            return
        named = self._voices.of_file(voice.sample)
        if voice.sample and named is None:
            self.voice.show_sound_file(Path(voice.sample).name)
        elif default:
            self.voice.show_voice(named.id if named else None, default.id, default.note)
        else:
            self.voice.show_voice(named.id if named else None)

    def show_look(self, view: ViewSettings, is_puppet: bool) -> None:
        self._looks.show_view(view, is_puppet)

    def _pick_character(self, character: str) -> None:
        if character == NEW:
            self.new_character_wanted.emit()
        else:
            self.character_picked.emit(character)
