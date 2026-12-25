"""Settings: the speech model that hears the words, and what it runs on."""

from pathlib import Path

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QFileDialog, QWidget

from characteranimator.app.settings_speech import SpeechChoice, SpeechOverview
from characteranimator.app.settings_store import SettingsStore
from characteranimator.window.background import Background
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.settings_parts import SettingsSaver, card, fill_page
from characteranimator.window.settings_speech_models import ModelList
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, row, text

HARDWARE = {"auto": "Automatic", "graphics card": "Graphics card", "processor": "Processor"}


class SpeechSection(QWidget):
    def __init__(
        self,
        settings: SettingsStore,
        saver: SettingsSaver,
        background: Background,
        project_root: Path,
    ):
        super().__init__()
        self._settings = settings
        self._saver = saver
        self._background = background
        self._speech = SpeechChoice(settings, project_root)
        self._models = ModelList()
        self._models.wanted.connect(self._use)
        self._problem = Banner("", Tone.BAD)
        self._problem.hide()
        self._hardware = Segmented(HARDWARE)
        self._hardware.picked.connect(lambda value: saver.change("speech.device", value))
        self._now = text("Looking…", "muted", wrap=True)
        fill_page(
            self,
            card(
                "Speech model",
                "Hears the words in the voice, and when each one is said. The ones in your folder "
                "for AI models are listed. You can also choose any other faster-whisper model.",
                self._problem,
                self._models,
                row(button("Browse to a folder…", self._browse), None),
            ),
            card(
                "Hearing the words",
                "This choice is only for hearing the words. Filming always needs the graphics "
                "card.",
                self._hardware,
                self._now,
            ),
        )
        saver.settled.connect(self.refresh)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        self._hardware.choose(self._settings.effective().speech.device)
        if self.isVisible():
            self._background.run(self._speech.look, self._show, self._show_failure)

    def _show(self, found: SpeechOverview) -> None:
        self._models.show_models(found, self._speech.is_automatic)
        self._show_problem(found.problem)
        self._now.setText(f"Now: {found.hardware}")

    def _show_failure(self, error: Exception) -> None:
        self._show_problem(str(error))

    def _show_problem(self, words: str) -> None:
        self._problem.show_words(words, Tone.BAD)
        self._problem.setVisible(bool(words))

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Where is the speech model?")
        if chosen:
            self._use(Path(chosen))

    def _use(self, folder: Path | None) -> None:
        """No folder means: the best model on this PC."""
        if folder is None:
            self._saver.run(self._speech.use_best)
        else:
            self._saver.run(lambda: self._speech.use_folder(folder))
