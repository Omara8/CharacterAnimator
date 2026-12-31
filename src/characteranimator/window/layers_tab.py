"""Who is in a video with several characters: one card for each layer."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from characteranimator.app.default_voice import NO_VOICE, settings_of
from characteranimator.app.errors import AppError
from characteranimator.app.job_events import (
    JobEvent,
    JobFailed,
    JobFinished,
    JobNeedsApproval,
    JobStarted,
    JobStopped,
)
from characteranimator.app.jobs import JobRunner
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_keeping import UsualVoice, VideoVoice
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.sound.effects import NORMAL
from characteranimator.window.background import Background
from characteranimator.window.character_here import ask_new_character
from characteranimator.window.faces import Faces
from characteranimator.window.folding import Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.job_bar import JobEvents
from characteranimator.window.layer_card import LayerCard
from characteranimator.window.material import dialogs
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.empty_state import EmptyState
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.open_layers import OpenLayer, OpenLayers
from characteranimator.window.short_names import shortened
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words, text

ABOUT = "Each layer is one character. Its default voice is already picked, and you can change it."
BUSY = "This video is being made. You can change its layers when that is done or stopped."
PRESET = "sound.preset"
RUNS = (JobStarted, JobFinished, JobNeedsApproval, JobStopped, JobFailed)
GAP = 10


class LayersTab(QWidget):
    changed = Signal()
    puppet_wanted = Signal()  # it is made on the Characters screen

    def __init__(
        self,
        layers: OpenLayers,
        settings: SettingsStore,
        voices: VoiceLibrary,
        presets: PresetLibrary,
        jobs: JobRunner,
        events: JobEvents,
        faces: Faces,
        background: Background,
    ):
        super().__init__()
        self._layers = layers
        self._settings = settings
        self._voices = voices
        self._presets = presets
        self._jobs = jobs
        self._faces = faces
        self._background = background
        self._cards: dict[str, LayerCard] = {}
        self.add = button("Add a layer", self._add, Look.TONAL, Drawing.PLUS)
        self._message = Notice(Tone.BAD, gap=12)
        self._busy = Notice(Tone.ACTIVE, gap=12)
        self._waiting = Notice(Tone.ACTIVE, gap=12)
        self._column = QVBoxLayout()
        self._column.setSpacing(GAP)
        content = column(gap=0)
        content.addLayout(self._column)
        content.addStretch(1)
        self._list = ScrollArea(content)
        self._empty = ScrollArea(
            EmptyState(
                Drawing.PERSON,
                "Nobody is in this video yet",
                "Add a layer for each character. You can choose who it is afterwards.",
                button("Add the first layer", self._add, Look.FILLED, Drawing.PLUS),
            )
        )
        self._views = QStackedWidget()
        for view in (self._list, self._empty):
            self._views.addWidget(view)
        self._snackbar = Snackbar(self)
        about = text(ABOUT, "muted", wrap=True)
        layout = column(about, self._busy, self._message, self._waiting, gap=0)
        layout.addSpacing(12)
        layout.addWidget(self._views, 1)
        self.setLayout(layout)
        events.happened.connect(self._follow)

    @property
    def cards(self) -> dict[str, LayerCard]:
        """By the id of the layer."""
        return self._cards

    def open_video(self, _video: str) -> None:
        self._message.leave()
        self._snackbar.leave()
        self._refresh()
        self._show_busy()

    # --- what is shown -----------------------------------------------------------------------

    def _refresh(self) -> None:
        layers = self._layers.all()
        names = {each.id: each.name for each in self._layers.characters.all()}
        for gone in self._cards.keys() - {layer.id for layer in layers}:
            card = self._cards.pop(gone)
            card.hide()  # it is only thrown away a moment later
            card.deleteLater()
        for place, layer in enumerate(layers):
            if layer.id not in self._cards:
                self._cards[layer.id] = self._new_card(layer.id)
            card = self._cards[layer.id]
            if self._column.indexOf(card) != place:
                self._column.insertWidget(place, card)
            self._show_layer(card, layer, names)
        self._views.setCurrentWidget(self._list if layers else self._empty)
        self._waiting.say_if_any(self._layers.waiting_words(), Tone.ACTIVE)

    def _show_layer(self, card: LayerCard, layer: OpenLayer, names: dict[str, str]) -> None:
        choices = self._layers.choices
        settings = choices.settings(layer.id)
        card.show_character(layer.name, choices.character(layer.id), names)
        card.show_voice(
            settings.voice, choices.default_voice(layer.id), self._layers.recording(layer.id)
        )
        card.preset.choose(settings.sound.preset)
        card.show_look(settings.performance, layer.is_puppet)
        self._faces.show(layer.character, card.face)

    def _new_card(self, layer: str) -> LayerCard:
        card = LayerCard(self._voices, self._presets)
        card.character_picked.connect(lambda character: self._use_character(layer, character))
        card.new_character_wanted.connect(lambda: self._use_new_character(layer))
        card.voice.picked.connect(lambda voice: self._use_voice(layer, voice))
        card.voice.recording_picked.connect(lambda file: self._use_recording(layer, file))
        card.preset.picked.connect(lambda preset: self._use_preset(layer, preset))
        card.look_changed.connect(lambda changes: self._use_look(layer, changes))
        card.copy_wanted.connect(lambda: self._copy(layer))
        card.remove_wanted.connect(lambda: self._remove(layer))
        return card

    # --- while it is made --------------------------------------------------------------------

    def _follow(self, event: JobEvent) -> None:
        if isinstance(event, RUNS) and event.job.request.video == self._layers.video:
            self._show_busy()

    def _show_busy(self) -> None:
        """The files of a layer must stay as they are while they are used."""
        is_busy = self._jobs.is_busy_with(self._layers.video)
        for part in (self._views, self.add):
            part.setEnabled(not is_busy)
        if is_busy:
            self._snackbar.leave()
            self._busy.say(BUSY, Tone.ACTIVE)
        else:
            self._busy.leave()

    # --- the layers --------------------------------------------------------------------------

    def _add(self) -> None:
        """Somebody who is not in the video yet, if there is anybody."""
        known = [character.id for character in self._layers.characters.all()]
        if not known:
            self._ask_character(self._add_layer)
            return
        used = {self._layers.choices.character(layer) for layer in self._cards}
        self._add_layer(next((each for each in known if each not in used), known[0]))

    def _add_layer(self, character: str) -> None:
        self._change(lambda: self._layers.videos.add_layer(self._layers.video, character))

    def _copy(self, layer: str) -> None:
        self._change(lambda: self._layers.videos.copy_layer(self._layers.video, layer))

    def _remove(self, layer: str) -> None:
        name = shortened(self._layers.videos.speaker_names(self._layers.video)[layer])
        if self._speaks_in_shared_script(layer) and not dialogs.ask(
            self,
            f"Remove the layer of {name}?",
            f"{name} speaks in the script for all. Those lines stay in the script, and you can "
            "give them to somebody else there.",
            "Remove",
            danger=True,
        ):
            return
        order = self._layers.library.names()
        if self._change(lambda: self._layers.videos.remove_layer(self._layers.video, layer)):
            video = self._layers.video
            self._snackbar.say(
                f"The layer of {name} was removed",
                "Undo",
                lambda: self._put_back(video, layer, order),
            )

    def _put_back(self, video: str, layer: str, order: list[str]) -> None:
        if video != self._layers.video:
            return
        library = self._layers.library

        def restore() -> None:
            back = library.restore(layer)
            library.put_in_order([back if each == layer else each for each in order])

        self._change(restore)

    def _speaks_in_shared_script(self, layer: str) -> bool:
        return self._layers.share_a_script and bool(self._layers.script(layer))

    # --- the choices of one layer ------------------------------------------------------------

    def _use_character(self, layer: str, character: str) -> None:
        video = self._layers.video
        self._change(lambda: self._layers.videos.choose_character(video, layer, character))

    def _use_new_character(self, layer: str) -> None:
        self._ask_character(lambda character: self._use_character(layer, character))
        self._refresh()  # the list goes back to who it was when nobody was added

    def _ask_character(self, use: Callable[[str], object]) -> None:
        """The first one ever added also becomes the character of new videos."""
        character = ask_new_character(
            self, self._layers.characters, self._background, self.puppet_wanted.emit
        )
        if character is None:
            return
        if not self._settings.effective().puppet:
            self._settings.change("puppet", character.id)
        use(character.id)

    def _use_voice(self, layer: str, voice: str) -> None:
        """Picking the default voice follows it, also when the character gets another one."""

        def use() -> None:
            default = self._layers.choices.default_voice(layer)
            is_default = default is not None and default.id == voice
            keeper = VideoVoice(self._layers.choices, UsualVoice(self._settings))
            keeper.video = layer
            keeper.write(NO_VOICE if is_default else settings_of(self._voices.get(voice)))
            if self._layers.recording(layer):
                self._layers.library.remove_recording(layer)

        self._change(use)

    def _use_recording(self, layer: str, file: Path) -> None:
        self._change(lambda: self._layers.library.set_recording(layer, file))

    def _use_preset(self, layer: str, preset: str) -> None:
        value = None if preset == NORMAL else preset
        self._change(lambda: self._layers.choices.change(layer, PRESET, value))

    def _use_look(self, layer: str, changes: dict[str, object]) -> None:
        def change() -> None:
            for key, value in changes.items():
                self._layers.choices.change(layer, key, value)

        self._change(change)

    def _change(self, change: Callable[[], object]) -> bool:
        """Returns whether it worked. Everything then shows what is really there."""
        self._message.leave()
        worked = True
        try:
            change()
        except (AppError, OSError) as error:
            self._message.say(error_words(error), Tone.BAD)
            worked = False
        self._refresh()
        self.changed.emit()
        return worked
