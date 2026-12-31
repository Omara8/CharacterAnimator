"""Lets the user hear a voice preset, on the microphone or on one of their voices."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QHideEvent, QShowEvent

from characteranimator.app.errors import AppError
from characteranimator.app.new_voice import add_voice
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.sound.effects import VoiceEffects
from characteranimator.window.file_picking import choose_file
from characteranimator.window.folding import Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.microphone_list import MicrophoneList
from characteranimator.window.settings_parts import ValueList
from characteranimator.window.sound_picture import SoundPicture
from characteranimator.window.theme import Tone
from characteranimator.window.try_sound import TrySound
from characteranimator.window.widgets import button, column, error_words, row, text

MICROPHONE, VOICE = "microphone", "voice"
BEFORE, AFTER = "before", "after"
HEADPHONES = (
    "Wear headphones, or the microphone hears the speakers and it gets loud. "
    "Nothing you say is saved."
)
LIVE_TOO = "Live is running: without headphones your viewers hear this as well."
NO_VOICES = "You have no voices yet. Add a sound file, or use your microphone."


class TryCard(Card):
    microphone_started = Signal()

    def __init__(self, voices: VoiceLibrary, sound: TrySound, microphone: str | None):
        """`microphone` is the one chosen at the start; None is the one Windows uses."""
        super().__init__(column(gap=12))
        self._voices = voices
        self._sound = sound
        self._effects = VoiceEffects()
        self._source = VOICE if voices.all() else MICROPHONE
        self._heard = AFTER
        self._is_on = self._live_runs = False
        self._sources = Segmented({MICROPHONE: "My microphone", VOICE: "One of my voices"})
        self._sources.picked.connect(self._use_source)
        self._microphones = MicrophoneList(microphone)
        self._microphones.chosen.connect(lambda _name: self._go_on())
        self._voice = ValueList({}, "Voice")
        self._voice.picked.connect(lambda _voice: self._go_on())
        self._add = button("Add a voice…", self._add_voice, Look.TEXT, Drawing.PLUS)
        self._play = button("", self._toggle, Look.FILLED)
        self._picture = SoundPicture()
        self._sides = Segmented({BEFORE: "Before", AFTER: "After"})
        self._sides.picked.connect(self._hear_side)
        self._note = text("", "muted", wrap=True)
        self._problem = Notice(Tone.BAD)
        self._lay_out()
        self._connect_sound()
        self._show()

    def use(self, effects: VoiceEffects) -> None:
        """Heard at once in what plays. What was just changed is also what is heard."""
        if effects != self._effects:
            self._effects, self._heard = effects, AFTER
            self._sound.change(self._wanted())
            self._show()

    def show_live(self, runs: bool) -> None:
        """Warn about the viewers of a live character that runs meanwhile."""
        self._live_runs = runs
        self._show()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._offer_voices(self._voice.currentData())
        self._show()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._stop()

    def _lay_out(self) -> None:
        which = row(self._microphones, self._voice, self._add)
        which.setStretch(0, 1)
        which.setStretch(1, 1)
        which.addStretch(0)
        hearing = row(self._play, self._picture, self._sides, gap=12)
        hearing.setStretch(1, 1)
        layout = self.layout()
        layout.addLayout(row(text("Try it", "heading"), None, self._sources))
        layout.addLayout(which)
        layout.addLayout(hearing)
        layout.addWidget(self._note)
        layout.addWidget(self._problem)

    def _connect_sound(self) -> None:
        self._sound.pictured.connect(self._picture.show_loudness)
        self._sound.moved.connect(self._picture.show_played)
        self._sound.heard.connect(self._picture.add)
        self._sound.ended.connect(self._end)

    def _wanted(self) -> VoiceEffects:
        return self._effects if self._heard == AFTER else VoiceEffects()

    def _offer_voices(self, chosen: str | None) -> None:
        voices = {voice.id: voice.name for voice in self._voices.all()}
        self._voice.offer(voices)
        if chosen in voices:
            self._voice.setCurrentIndex(self._voice.findData(chosen))

    def _use_source(self, source: str) -> None:
        if source != self._source:
            self._stop()
            self._source = source
            self._problem.leave()
            self._picture.clear()
            self._show()

    def _hear_side(self, side: str) -> None:
        self._heard = side
        self._sound.change(self._wanted())

    def _go_on(self) -> None:
        """What plays goes on with the microphone or voice that was just chosen."""
        if self._is_on:
            self._start()
        else:
            self._picture.clear()

    def _toggle(self) -> None:
        if self._is_on:
            self._stop()
        else:
            self._start()

    def _start(self) -> None:
        self._problem.leave()
        self._picture.clear()
        if self._source == MICROPHONE:
            self._sound.hear_microphone(self._microphones.name, self._wanted())
            self.microphone_started.emit()
        else:
            try:
                file = self._voices.get(self._voice.currentData()).file
            except AppError as error:
                self._end(error_words(error))
                return
            self._sound.play(file, self._wanted())
        self._is_on = True
        self._show()

    def _stop(self) -> None:
        self._sound.stop()
        self._end("")

    def _end(self, why: str) -> None:
        self._is_on = False
        if why:
            self._problem.say(why, Tone.BAD)
        self._show()

    def _add_voice(self) -> None:
        file = choose_file(self, "Choose a voice", "Sound (*.wav *.mp3)")
        if not file:
            return
        self._stop()
        self._problem.leave()
        try:
            self._offer_voices(add_voice(self._voices, file).id)
        except (AppError, OSError) as error:
            self._problem.say(error_words(error), Tone.BAD)
        self._picture.clear()
        self._show()

    def _show(self) -> None:
        is_voice = self._source == VOICE
        self._sources.choose(self._source)
        self._sides.choose(self._heard)
        self._microphones.setVisible(not is_voice)
        self._voice.setVisible(is_voice and self._voice.count() > 0)
        self._add.setVisible(is_voice)
        self._play.setText("Stop" if self._is_on else "Play" if is_voice else "Hear myself")
        self._play.set_drawing(Drawing.STOP if self._is_on else Drawing.PLAY)
        self._play.setEnabled(not is_voice or self._voice.count() > 0)
        self._note.setText(self._note_words())
        self._note.setVisible(bool(self._note.text()))

    def _note_words(self) -> str:
        if self._source == MICROPHONE:
            return f"{HEADPHONES} {LIVE_TOO}" if self._live_runs else HEADPHONES
        return "" if self._voice.count() else NO_VOICES
