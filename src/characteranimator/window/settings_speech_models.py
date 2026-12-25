"""Settings: the speech models on this PC, one line each, of which one is chosen."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QLabel, QWidget

from characteranimator.app.settings_speech import SpeechOverview
from characteranimator.transcribing.models import SpeechModel
from characteranimator.window.material.radio import RadioButton
from characteranimator.window.widgets import breakable, column, empty, text

AUTOMATIC = "Automatic, the best one on this PC"
NOTE_INDENT = 44  # puts a note under the words of its radio button


class ModelList(QWidget):
    wanted = Signal(object)  # the folder of a model, or None for the best one

    def __init__(self):
        super().__init__()
        self._group = QButtonGroup(self)
        self._listed: list[SpeechModel] | None = None
        self._buttons: dict[Path | None, RadioButton] = {}
        self._best = _note("")
        self._lines = column()
        layout = column(gap=8)
        layout.addLayout(self._lines)
        self.setLayout(layout)

    def show_models(self, found: SpeechOverview, automatic: bool) -> None:
        """The lines are only built again when the models are other ones."""
        if found.models != self._listed:
            self._build(found.models)
        in_use = found.in_use
        self._best.setText(f"Now: {in_use.name}" if automatic and in_use else "")
        self._best.setVisible(bool(self._best.text()))
        chosen = None if automatic or not in_use else in_use.folder
        self._buttons[chosen].setChecked(True)

    def _build(self, models: list[SpeechModel]) -> None:
        empty(self._lines)
        self._listed = list(models)
        self._best = _note("")
        self._buttons = {}
        self._add_line(None, AUTOMATIC, self._best)
        for model in models:
            self._add_line(model.folder, model.name, _note(_about(model)))

    def _add_line(self, folder: Path | None, name: str, note: QLabel) -> None:
        choice = RadioButton(name)
        choice.clicked.connect(lambda _checked: self.wanted.emit(folder))
        self._group.addButton(choice)
        self._buttons[folder] = choice
        line = QWidget()
        line.setLayout(column(choice, note, gap=0))
        self._lines.addWidget(line)


def _note(words: str) -> QLabel:
    result = text(words, "muted", wrap=True)
    result.setContentsMargins(NOTE_INDENT, 0, 0, 0)
    return result


def _about(model: SpeechModel) -> str:
    return f"{model.size_gb:.1f} GB, {model.languages}. {breakable(str(model.folder))}"
