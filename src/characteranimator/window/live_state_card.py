"""The top of the Live screen: what the live service does now, and starting and stopping it."""

from PySide6.QtCore import Signal

from characteranimator.service.client import LiveState
from characteranimator.window.folding import Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.live_remote import LiveNews
from characteranimator.window.live_sound import Sound, sound_of
from characteranimator.window.live_voice import MICROPHONE, RECORDING
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row, text

OFF = "Choose below, then press Start. It runs in the background."
COMING = "The character comes up in a few seconds."
NOBODY = "Add a 3D character first, right below."
HIDDEN = "It pauses, and uses almost nothing of this PC."
HEARS = {MICROPHONE: "listens to the microphone", RECORDING: "listens to a recording"}
SENDS = {
    Sound.SENDING: "Picture and voice go out as two separate sources.",
    Sound.MUTED: "The voice is muted, only the picture goes out.",
    Sound.SILENT: "Only the picture goes out.",
}


class LiveStateCard(Card):
    start_wanted = Signal()
    stop_wanted = Signal()
    show_wanted = Signal()

    def __init__(self):
        self._chip = StatusChip("Checking", Tone.ACTIVE)
        self._words = text("", "muted", wrap=True)
        self._start = button("Start", self._ask_to_start, Look.FILLED, Drawing.PLAY)
        self._show = button("Show", self._ask_to_show, Look.FILLED, Drawing.PLAY)
        self._stop = button("Stop", self._ask_to_stop, Look.OUTLINED, Drawing.STOP)
        self._problem = Notice(Tone.BAD, gap=12)
        line = row(self._chip, self._words, self._show, self._stop, self._start, gap=12)
        line.setStretch(1, 1)
        self._words.setMinimumHeight(self._start.sizeHint().height())  # the same without a button
        layout = column(gap=0)
        layout.addLayout(line)
        layout.addWidget(self._problem)
        super().__init__(layout)
        self._offer()

    def show_news(self, news: LiveNews, name: str) -> None:
        """`name` is that of the character on stage or chosen, empty when there is none."""
        state = news.state
        if state is None:
            self._show_off(news.problem, bool(name))
        elif state.character is None and not news.problem:
            self._show_busy("Starting", COMING)
            self._offer(self._stop)
        elif state.shown:
            self._chip.show_words("Live", Tone.GOOD)
            self._words.setText(_doing(state, name))
            self._offer(self._stop)
        else:
            self._chip.show_words("Hidden", Tone.QUIET)
            self._words.setText(HIDDEN)
            self._offer(self._show, self._stop)
        if news.problem:
            self._problem.say(news.problem, Tone.BAD)
        else:
            self._problem.leave()

    def _show_off(self, problem: str, has_character: bool) -> None:
        if problem:
            self._chip.show_words("Problem", Tone.BAD)
        else:
            self._chip.show_words("Not running", Tone.QUIET)
        self._words.setText(OFF if has_character else NOBODY)
        self._start.setEnabled(has_character)
        self._offer(self._start)

    def _ask_to_start(self) -> None:
        self._show_busy("Starting", COMING)
        self.start_wanted.emit()

    def _ask_to_show(self) -> None:
        self.show_wanted.emit()

    def _ask_to_stop(self) -> None:
        self._show_busy("Stopping", "")
        self.stop_wanted.emit()

    def _show_busy(self, word: str, words: str) -> None:
        self._chip.show_words(word, Tone.ACTIVE)
        self._words.setText(words)
        self._problem.leave()
        self._offer()

    def _offer(self, *buttons: object) -> None:
        for one in (self._show, self._stop, self._start):
            one.setVisible(one in buttons)


def _doing(state: LiveState, name: str) -> str:
    hears = HEARS.get(state.listening.to, "listens to nothing")
    who = name or "The character"
    return f"{who} {hears}. {SENDS[sound_of(state)]} It goes on when you close this app."
