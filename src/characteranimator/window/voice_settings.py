"""Which voice reads a script, and how: for every video in Settings, or for one in the video."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.voice_keeping import VoiceKeeper
from characteranimator.app.voices import VoiceOffer, VoiceService
from characteranimator.voices.licences import CommercialUse
from characteranimator.window.background import Background
from characteranimator.window.folding import Fold, Notice
from characteranimator.window.get_here import GetHere, needed_for_a_voice
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import Banner
from characteranimator.window.models_work import ModelWork
from characteranimator.window.theme import Tone
from characteranimator.window.voice_model_card import VoiceModelCard
from characteranimator.window.voice_program_card import VoiceProgramCard
from characteranimator.window.voice_source_card import VoiceSourceCard
from characteranimator.window.voice_speaking_card import VoiceSpeakingCard
from characteranimator.window.voice_test_card import VoiceTestCard
from characteranimator.window.widgets import button, column, error_words, row

NO_MODEL = "Download a voice model in the Models part of the settings, then try again."


class VoiceSettingsCard(QWidget):
    """Asks the voice engine what it has each time it is shown. Every choice is saved at once."""

    changed = Signal()

    def __init__(
        self,
        keeper: VoiceKeeper,
        voices: VoiceService,
        background: Background,
        work: ModelWork,
        is_short: bool = False,
    ):
        """`is_short` puts whose voice it is first, and folds away the rest."""
        super().__init__()
        self._keeper = keeper
        self._voices = voices
        self._background = background
        self._offer = VoiceOffer([], [])
        self._is_missing = False
        self._program = VoiceProgramCard(self.look)
        self._message = Banner("", Tone.BAD)
        self._message.hide()
        self._model = VoiceModelCard()
        self._limit = Notice(Tone.WARNING)  # what the licence forbids, also while folded away
        self._source = VoiceSourceCard(voices.library)
        self._speaking = VoiceSpeakingCard()
        self._test = VoiceTestCard(keeper, voices, background)
        for part in (self._model, self._source, self._speaking):
            part.changed.connect(self._save)
        self._get = GetHere(
            work,
            needed_for_a_voice,
            "Get a voice for your scripts",
            "It copies a voice from a short sound file and reads your script with it. "
            "Everything stays on this PC.",
        )
        self._choices = QWidget()
        self._choices.setLayout(self._short_order() if is_short else self._full_order())
        self._choices.hide()
        self.setLayout(column(self._get, self._program, self._choices, None, gap=0))
        work.files_changed.connect(self._look_if_visible)
        work.changed.connect(self._show_place)

    def _full_order(self) -> QVBoxLayout:
        return column(self._message, self._model, self._source, self._speaking, self._test, gap=12)

    def _short_order(self) -> QVBoxLayout:
        more = QWidget()
        more.setLayout(column(self._model, self._speaking, gap=12))
        self._more = Fold(more, gap=12)
        self._more.set_open(False)
        self._show_more = button("More choices", self._toggle_more, Look.TEXT, Drawing.SLIDERS)
        layout = column(self._message, self._source, self._limit, self._test, gap=12)
        layout.addLayout(row(self._show_more, None))
        layout.addWidget(self._more)
        layout.setSpacing(12)
        return layout

    def _toggle_more(self) -> None:
        opens = self._more.isHidden()
        self._more.set_open(opens)
        self._show_more.setText("Fewer choices" if opens else "More choices")

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.look()

    def look(self) -> None:
        """Ask the voice engine what is installed. Choices already on show stay there meanwhile."""
        self._message.hide()
        self._test.forget()
        if self._choices.isHidden():
            self._program.show_looking()
            self._program.show()
            self._get.hide()
        self._background.run(self._voices.offer, self._show_offer, self._show_failure)

    def _look_if_visible(self) -> None:
        if self.isVisible():
            self.look()

    def _show_place(self) -> None:
        """What can be downloaded became known after the engine was asked."""
        if self._is_missing and self._get.is_needed:
            self._program.hide()
        self._get.setVisible(self._is_missing and self._get.is_needed)

    def _show_offer(self, offer: VoiceOffer) -> None:
        self._offer = offer
        self._is_missing = bool(offer.problem) or not offer.models
        if offer.problem:
            self._show_program("The voice engine was not found", offer.problem)
        elif not offer.models:
            self._show_program("No voice model yet", NO_MODEL)
        else:
            self._refresh()
            self._program.hide()
            self._choices.show()
        self._show_place()

    def _show_failure(self, error: Exception) -> None:
        self._show_program("The voice engine could not be used", error_words(error))

    def _show_program(self, title: str, words: str) -> None:
        self._choices.hide()
        self._program.show_problem(title, words)
        self._program.show()

    def _save(self, values: dict) -> None:
        """Leaving a field without changing it saves nothing."""
        now = self._keeper.read()
        if all(getattr(now, name) == value for name, value in values.items()):
            return
        words = ""
        try:
            self._keeper.write(values)
        except AppError as error:
            words = error_words(error)
        self._message.show_words(words, Tone.BAD)
        self._message.setVisible(bool(words))
        self._refresh()
        self.changed.emit()

    def _refresh(self) -> None:
        voice = self._keeper.read()
        model = self._model.show_choice(voice, self._offer.models)
        if model and model.licence.commercial_use is CommercialUse.NO:
            self._limit.say(model.licence.statement, Tone.WARNING)
        else:
            self._limit.leave()
        self._source.show_choice(
            voice, model, self._offer.voices, self._keeper.default(), self._keeper.missing_default()
        )
        self._speaking.show_choice(voice)
        self._test.allow(model is not None)
