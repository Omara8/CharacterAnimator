"""The cards that choose how a video looks: for one video, and for new ones in the settings."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.characters import Character
from characteranimator.app.settings_model import AppSettings
from characteranimator.character_kind import CharacterKind
from characteranimator.window.character_picker import CharacterPicker
from characteranimator.window.corner_picker import WHOLE_PICTURE, CornerPicker
from characteranimator.window.folding import Fold, Notice
from characteranimator.window.material.card import Card
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.radio_lines import Choice, RadioLines
from characteranimator.window.settings_parts import card
from characteranimator.window.theme import Tone
from characteranimator.window.view_choices import ViewChoices
from characteranimator.window.widgets import column, row, text

BACKGROUNDS = {"transparent": "Transparent", "green": "Green screen", "blue": "Blue screen"}
BACKGROUND_NOTES = {
    "transparent": "Nothing behind the character: lay it over your own footage.",
    "green": "A finished video with the voice, on plain green.",
    "blue": "A finished video with the voice, on plain blue.",
}
PUPPET_NOTE = "A 2D puppet always faces you. The camera and the corners are for 3D characters."
EXPORTS = {
    "resolve-open": Choice(
        "Track in the open DaVinci project",
        "Added on new tracks of the timeline that is open. Your own clips are not touched. "
        "The free version of DaVinci refuses this.",
    ),
    "resolve-new": Choice(
        "New DaVinci project",
        "A new project with the character and the voice. The free version of DaVinci refuses this.",
    ),
    "file": Choice(
        "Transparent video and a timeline",
        "Also makes a timeline file that you can import in DaVinci.",
    ),
    "video": Choice("Only the transparent video", "The video and the voice, each as a file."),
}
GAP = 12


class LookCards(QWidget):
    """Shows the choices that matter for a character; the other cards fold away."""

    character_picked = Signal(str)
    changed = Signal(dict)  # the new value of each setting, by dotted key

    def __init__(
        self,
        cameras: CameraLibrary,
        more: dict[str, Card] | None = None,
        has_character: bool = True,
    ):
        """`more` are cards by name, to stand before the last one."""
        super().__init__()
        self._body_now = ""
        self._is_puppet = False
        self._character = CharacterPicker()
        self._character.picked.connect(self.character_picked)
        self._view = ViewChoices(cameras)
        self._view.changed.connect(self._change_performance)
        self._background = Segmented(BACKGROUNDS)
        self._background.setAccessibleName("Background")
        self._background.picked.connect(lambda name: self._change_performance({"background": name}))
        self._background_note = text("", "muted", wrap=True)
        self._puppet_note = Notice(Tone.QUIET)
        self._corner = CornerPicker()
        self._corner.picked.connect(self._pick_corner)
        self._export = RadioLines(EXPORTS)
        self._export.picked.connect(lambda mode: self.changed.emit({"export.mode": mode}))
        who = {"character": card("Character", "", self._character)} if has_character else {}
        cards = {
            **who,
            "view": card("Body and camera", "", self._view),
            "background": card(
                "Background",
                "",
                row(self._background, None, gap=0),
                self._background_note,
                self._puppet_note,
            ),
            "corner": card("Where on the screen", "", self._corner),
            **(more or {}),
            "export": card("When it is done", "", self._export),
        }
        first = next(iter(cards))
        self._folds = {
            name: Fold(each, 0 if name == first else GAP) for name, each in cards.items()
        }
        self.setLayout(column(*self._folds.values(), None, gap=0))

    @property
    def is_puppet(self) -> bool:
        return self._is_puppet

    @property
    def shown_cards(self) -> set[str]:
        return {name for name, fold in self._folds.items() if not fold.isHidden()}

    def show_card(self, name: str, shown: bool) -> None:
        self._folds[name].set_open(shown)

    def show_look(
        self, characters: list[Character], in_use: str | None, settings: AppSettings
    ) -> None:
        performance = settings.performance
        kinds = {character.id: character.kind for character in characters}
        self._is_puppet = kinds.get(in_use) is CharacterKind.PUPPET
        self._body_now = performance.body
        self._character.show_choice(characters, in_use)
        self._view.show_view(performance)
        self._background.choose(performance.background)
        self._background_note.setText(BACKGROUND_NOTES[performance.background])
        if self._is_puppet:
            self._puppet_note.say(PUPPET_NOTE, Tone.QUIET)
        else:
            self._puppet_note.leave()
        self._corner.choose(performance.corner)
        self._export.choose(settings.export.mode)
        self.show_card("view", not self._is_puppet)
        self.show_card("corner", not self._is_puppet)
        self.show_card("export", performance.is_transparent)

    def _change_performance(self, changes: dict[str, object]) -> None:
        self.changed.emit({f"performance.{name}": value for name, value in changes.items()})

    def _pick_corner(self, corner: str) -> None:
        """A whole body in a small box is hard to see, so it starts with the torso."""
        changes = {"corner": corner}
        if corner != WHOLE_PICTURE and self._body_now == "full":
            changes["body"] = "torso"
        self._change_performance(changes)
