"""Chooses what the live character listens to, and starts and stops the listening."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QWidget

from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import RECORDING_FILES
from characteranimator.service.client import LiveState
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.microphone_list import MicrophoneList
from characteranimator.window.widgets import button, column, row, text

RECORDING, MICROPHONE, NOTHING = "recording", "microphone", "nothing"
RECORDING_SETTING, MICROPHONE_SETTING = "live_recording", "live_microphone"


class LiveVoice(QWidget):
    wanted = Signal(str, object)  # what to listen to, and which one

    def __init__(self, settings: SettingsStore):
        super().__init__()
        self._settings = settings
        self._source = MICROPHONE
        self._is_on = False
        self._recording = settings.effective().live_recording
        self._choice = Segmented({RECORDING: "A recording", MICROPHONE: "Microphone"})
        self._choice.picked.connect(self._use)
        self._microphones = MicrophoneList(settings.effective().live_microphone)
        self._microphones.chosen.connect(self._use_microphone)
        self._note = text("", "muted", wrap=True)
        self._browse = button("Browse…", self._pick_file, Look.TEXT)
        self._listen = button("Listen", self._toggle, Look.TONAL, Drawing.PLAY)
        self._listen.setEnabled(False)
        file = row(self._note, self._browse)
        file.setStretch(0, 1)
        layout = column(gap=12)
        layout.addWidget(text("Listens to", "heading"))
        layout.addLayout(row(self._choice, None, self._listen))
        layout.addWidget(self._microphones)
        layout.addLayout(file)
        self.setLayout(layout)
        self._show()

    def show_state(self, state: LiveState | None) -> None:
        """While it listens the service knows best; otherwise the choice made here stays."""
        self._is_on = state is not None and state.listening.to != NOTHING
        self._listen.setEnabled(state is not None and state.shown)
        if self._is_on:
            self._source = state.listening.to
            if self._source == MICROPHONE:
                self._microphones.show_name(state.listening.name)
            else:
                self._recording = state.listening.name
        self._show()

    def _toggle(self) -> None:
        if self._is_on:
            self.wanted.emit(NOTHING, None)
        elif self._source == MICROPHONE:
            self.wanted.emit(MICROPHONE, self._microphones.name)
        elif self._recording:
            self.wanted.emit(RECORDING, self._recording)
        else:
            self._pick_file()

    def _use(self, source: str) -> None:
        if self._is_on and source != self._source:
            self._is_on = False
            self.wanted.emit(NOTHING, None)
        self._source = source
        self._show()

    def _use_microphone(self, name: str | None) -> None:
        """While it listens, it goes on with the new microphone at once."""
        self._settings.change(MICROPHONE_SETTING, name)
        if self._is_on:
            self.wanted.emit(MICROPHONE, name)

    def _pick_file(self) -> None:
        kinds = " ".join(f"*{suffix}" for suffix in RECORDING_FILES)
        chosen, _kind = QFileDialog.getOpenFileName(
            self, "Choose a recording", "", f"Recordings ({kinds})"
        )
        if chosen:
            self._settings.change(RECORDING_SETTING, chosen)
            self._recording = chosen
            if self._is_on:
                self.wanted.emit(RECORDING, chosen)
            self._show()

    def _show(self) -> None:
        self._choice.choose(self._source)
        self._listen.setText("Stop listening" if self._is_on else "Listen")
        self._listen.set_drawing(Drawing.STOP if self._is_on else Drawing.PLAY)
        self._microphones.setVisible(self._source == MICROPHONE)
        self._browse.setVisible(self._source == RECORDING)
        self._note.setText(self._words())

    def _words(self) -> str:
        if self._source == MICROPHONE:
            return "Nothing you say is saved. Wear headphones if other sound is playing."
        return Path(self._recording).name if self._recording else "No recording chosen yet."
