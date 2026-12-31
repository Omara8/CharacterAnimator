"""The voice of the live character: which microphone, how it sounds, and whether it goes out."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QWidget

from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import RECORDING_FILES
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.service.client import LiveState
from characteranimator.sound.effects import NORMAL
from characteranimator.window.background import Background
from characteranimator.window.file_picking import choose_file
from characteranimator.window.icons import Drawing
from characteranimator.window.live_sound import LevelMeter, Sound, sound_of
from characteranimator.window.live_stream_steps import NOT_TWICE
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.microphone_list import MicrophoneList
from characteranimator.window.preset_list import PresetChoice
from characteranimator.window.settings_parts import SettingsSaver
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row, text

RECORDING, MICROPHONE = "recording", "microphone"
LIFT = 4  # puts the button level with the boxes beside it, below their labels
PRIVATE = "Nothing you say is saved."
CHIPS = {
    Sound.OFF: ("Not live", Tone.QUIET),
    Sound.MUTED: ("Muted", Tone.WARNING),
    Sound.SENDING: ("Sound goes out", Tone.GOOD),
    Sound.SILENT: ("No sound goes out", Tone.WARNING),
}


class LiveVoice(QWidget):
    """The settings keep every choice. The signals are for a live service that already runs."""

    wanted = Signal(str, object)  # what to listen to, and which one
    preset_wanted = Signal(str)
    mute_wanted = Signal(bool)

    def __init__(
        self,
        settings: SettingsStore,
        saver: SettingsSaver,
        presets: PresetLibrary,
        background: Background,
        look_at_level: Callable[[], float],
    ):
        """`look_at_level` is slow and only called in the background."""
        super().__init__()
        self._settings, self._saver = settings, saver
        self._state: LiveState | None = None
        now = settings.effective()
        self._recording = now.live_recording
        self._preset = now.live_preset or NORMAL  # the saved one
        self._meter = LevelMeter(background, look_at_level)
        self._chip = StatusChip(*CHIPS[Sound.OFF])
        self._microphones = MicrophoneList(now.live_microphone)
        self._microphones.chosen.connect(self._use_microphone)
        self._presets = PresetChoice(presets)
        self._presets.picked.connect(self._use_preset)
        self._mute = button("Mute", self._toggle_mute, Look.TONAL, Drawing.SPEAKER)
        layout = column(gap=12)
        layout.addLayout(row(text("Your voice", "heading"), None, self._meter, self._chip, gap=12))
        layout.addLayout(self._choices())
        layout.addWidget(text(f"{NOT_TWICE} {PRIVATE}", "faint", wrap=True))
        layout.addWidget(self._make_recording())
        self.setLayout(layout)
        self.show_state(None)

    def showEvent(self, event: QShowEvent) -> None:
        """Another screen may have changed the saved preset."""
        super().showEvent(event)
        self._preset = self._settings.effective().live_preset or NORMAL
        self._show_preset()

    def show_state(self, state: LiveState | None) -> None:
        """While it runs the service knows best; otherwise the saved choices stay."""
        self._state = state
        if state and state.listening.to == MICROPHONE:
            self._microphones.show_name(state.listening.name)
        elif state and state.listening.to == RECORDING:
            self._recording = state.listening.name
        sound = sound_of(state)
        self._chip.show_words(*CHIPS[sound])
        self._meter.set_on(sound in (Sound.SENDING, Sound.SILENT))
        self._mute.setEnabled(sound is not Sound.OFF)
        self._mute.setText("Unmute" if state and state.muted else "Mute")
        self._show_preset()
        self._show_recording()

    def _choices(self) -> QHBoxLayout:
        choices = row(self._microphones, self._presets, gap=12)
        for place in range(choices.count()):
            choices.setStretch(place, 1)
        choices.addLayout(column(None, self._mute, gap=0))
        choices.itemAt(2).layout().setContentsMargins(0, 0, 0, LIFT)
        return choices

    def _make_recording(self) -> QWidget:
        self._hears = text("", "muted", wrap=True)
        self._back = button("Use the microphone", self._go_back, Look.TEXT, Drawing.MICROPHONE)
        self._again = button("Play the last one again", self._play_again, Look.TEXT, Drawing.PLAY)
        self._browse = button("Play a recording…", self._pick_file, Look.TEXT, Drawing.FOLDER)
        line = row(self._hears, self._back, self._again, self._browse, gap=4)
        line.setStretch(0, 1)
        line.setAlignment(self._hears, Qt.AlignmentFlag.AlignVCenter)
        self._other = QWidget()
        self._other.setLayout(line)
        return self._other

    def _use_microphone(self, name: str | None) -> None:
        self._saver.change("live_microphone", name)
        self.wanted.emit(MICROPHONE, name)

    def _use_preset(self, preset_id: str) -> None:
        self._preset = preset_id
        self._saver.change("live_preset", None if preset_id == NORMAL else preset_id)
        self.preset_wanted.emit(preset_id)

    def _toggle_mute(self) -> None:
        self.mute_wanted.emit(not self._state.muted)

    def _go_back(self) -> None:
        self.wanted.emit(MICROPHONE, self._microphones.name)

    def _play_again(self) -> None:
        self.wanted.emit(RECORDING, self._recording)

    def _pick_file(self) -> None:
        kinds = " ".join(f"*{suffix}" for suffix in RECORDING_FILES)
        if file := choose_file(self, "Choose a recording", f"Recordings ({kinds})"):
            self._recording = str(file)
            self._saver.change("live_recording", self._recording)
            self._play_again()

    def _show_preset(self) -> None:
        self._presets.choose(self._state.preset if self._state else self._preset)

    def _show_recording(self) -> None:
        """Only while it runs: a recording is for trying the character out."""
        self._other.setVisible(self._state is not None and self._state.shown)
        if self._state is None:
            return
        source = self._state.listening.to
        self._back.setVisible(source != MICROPHONE)
        self._again.setVisible(source == MICROPHONE and self._recording is not None)
        self._hears.setText(self._hears_words(source))

    def _hears_words(self, source: str) -> str:
        if source == RECORDING:
            return f"It acts to {Path(self._recording).name}, which only plays on your speakers."
        if source == MICROPHONE:
            return "To try it out, it can also act to a recording."
        return "It listens to nothing now."
