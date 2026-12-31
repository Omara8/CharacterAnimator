"""What other programs receive from the live character now: its picture and its voice."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from characteranimator.service.client import LiveState
from characteranimator.window.icons import Drawing
from characteranimator.window.live_sound import Sound, sound_of
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row, sign, text

SENDING, OFF = ("Sending", Tone.GOOD), ("Off", Tone.QUIET)
VOICES = {
    Sound.OFF: OFF,
    Sound.MUTED: ("Muted", Tone.WARNING),
    Sound.SENDING: SENDING,
    Sound.SILENT: ("No sound", Tone.WARNING),
}


class LiveOutputs(Card):
    help_wanted = Signal()

    def __init__(self):
        self._picture, self._voice = StatusChip(*OFF), StatusChip(*OFF)
        self._pace = text("", "faint")
        layout = column(text("Goes to Streamlabs or OBS", "heading"), gap=8)
        layout.addLayout(_line(Drawing.VIDEO, "Picture", self._pace, self._picture))
        layout.addLayout(_line(Drawing.WAVES, "Voice", self._voice))
        how = button("How to add them", self._ask_for_help, Look.TEXT)
        layout.addLayout(row(how, None))
        super().__init__(layout)

    def show_state(self, state: LiveState | None) -> None:
        is_seen = state is not None and state.shown and state.character is not None
        self._picture.show_words(*(SENDING if is_seen else OFF))
        self._pace.setText(f"{state.pictures_per_second:.0f} a second" if is_seen else "")
        self._voice.show_words(*VOICES[sound_of(state)])

    def _ask_for_help(self) -> None:
        self.help_wanted.emit()


def _line(drawing: Drawing, words: str, *states: QWidget) -> QHBoxLayout:
    return row(sign(drawing, 20), text(words), None, *states, gap=12)
