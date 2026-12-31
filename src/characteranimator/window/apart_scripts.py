"""A script for each layer: the layers at the left, and one place to write beside them."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QHideEvent, QResizeEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.layers import Layers
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.window.each_layer import EachLayer
from characteranimator.window.faces import Faces
from characteranimator.window.folding import Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.scheme import Type
from characteranimator.window.open_layers import OpenLayer, OpenLayers
from characteranimator.window.script_tab import ScriptTab
from characteranimator.window.short_text import ShortText
from characteranimator.window.theme import Tone
from characteranimator.window.try_sound import TrySound
from characteranimator.window.widgets import button, column, error_words, row

ROOM_FOR_TAGS = 1040  # with less, the moods and moves open in front of the app


class ApartScripts(EachLayer):
    changed = Signal()  # after each save

    def __init__(self, layers: OpenLayers, script: ScriptTab, voice: "VoiceLine", faces: Faces):
        self._script = script
        self._voice = voice
        self._tags = button("Moods and moves…", script.ask_tag, Look.TONAL, Drawing.PLUS)
        self._tags.hide()
        top = row(voice, self._tags, gap=12)
        top.setStretch(0, 1)
        layout = column(gap=12)
        layout.addLayout(top)
        layout.addWidget(script, 1)
        beside = QWidget()
        beside.setLayout(layout)
        self._library: Layers | None = None  # the one `script` reads from
        super().__init__(layers, faces, beside)
        script.changed.connect(self._show_list)
        script.changed.connect(self.changed)

    def save(self) -> None:
        self._script.save()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        has_room = self.width() >= ROOM_FOR_TAGS
        self._script.show_tag_list(has_room)
        self._tags.setVisible(not has_room)

    def _show_layer(self, layer: OpenLayer) -> None:
        self._script.save()
        if self._library is not self._layers.library:
            self._library = self._layers.library
            self._script.take_from(self._library)
        self._script.open_video(layer.id)
        self._voice.show_layer(layer)


class VoiceLine(QWidget):
    """Who speaks the script that is open, with a button to hear them."""

    def __init__(
        self, layers: OpenLayers, voices: VoiceLibrary, presets: PresetLibrary, sound: TrySound
    ):
        super().__init__()
        self._layers = layers
        self._voices = voices
        self._presets = presets
        self._sound = sound
        self._file: Path | None = None
        self._preset: str | None = None
        self._plays = False
        self._name = ShortText("", Type.TITLE_MEDIUM)
        self._words = ShortText("", Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT)
        self._hear = button("Hear it", self._toggle, Look.TONAL, Drawing.PLAY)
        self._problem = Notice(Tone.BAD, gap=8)
        top = row(gap=12)
        top.addLayout(column(None, self._name, self._words, None, gap=2), 1)
        top.addWidget(self._hear)
        layout = column(gap=0)
        layout.addLayout(top)
        layout.addWidget(self._problem)
        self.setLayout(layout)
        sound.ended.connect(self._end)

    def show_layer(self, layer: OpenLayer) -> None:
        self._stop()
        self._problem.leave()
        settings = self._layers.choices.settings(layer.id)
        recording = self._layers.recording(layer.id)
        sample = settings.voice.sample
        self._preset = settings.sound.preset
        named = self._voices.of_file(sample)
        self._file = recording or (named.file if named else Path(sample) if sample else None)
        if recording:
            voice = "Your recording"
        elif self._file:
            voice = f"Voice: {named.name if named else self._file.stem}"
        else:
            voice = "Voice: a saved one" if settings.voice.voice else "No voice yet"
        self._name.set_words(layer.name)
        self._words.set_words(f"{voice} · Preset: {self._preset_name()}")
        self._hear.setVisible(self._file is not None and self._file.is_file())

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._stop()

    def _preset_name(self) -> str:
        if self._preset is None:
            return "Normal"
        try:
            return self._presets.get(self._preset).name
        except AppError:
            return "no longer there"

    def _toggle(self) -> None:
        if self._plays:
            self._stop()
            return
        self._problem.leave()
        try:
            self._sound.play(self._file, self._presets.effects(self._preset))
        except AppError as error:
            self._problem.say(error_words(error), Tone.BAD)
            return
        self._show_playing(True)

    def _stop(self) -> None:
        if self._plays:
            self._sound.stop()
            self._show_playing(False)

    def _end(self, why: str) -> None:
        if self._plays:
            self._show_playing(False)
            if why:
                self._problem.say(why, Tone.BAD)

    def _show_playing(self, plays: bool) -> None:
        self._plays = plays
        self._hear.setText("Stop" if plays else "Hear it")
        self._hear.set_drawing(Drawing.STOP if plays else Drawing.PLAY)
