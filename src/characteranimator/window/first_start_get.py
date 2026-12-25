"""The step of the first start that downloads what is missing, once the user has chosen."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QLayout, QWidget

from characteranimator import ai_folder
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.downloads.items import Item, ItemStatus, State
from characteranimator.window.first_start_before import EarlierCopy
from characteranimator.window.first_start_get_line import GetLine
from characteranimator.window.first_start_page import step_page
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.fields import TextField
from characteranimator.window.models_progress import ProgressPanel
from characteranimator.window.models_questions import agrees_to_limits
from characteranimator.window.models_words import disk_words, download_words, is_here, size_words
from characteranimator.window.models_work import ModelWork
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, empty, error_words, row, text

WIDEST = 840
NOTE = "Nothing is downloaded until you press the button. The app also offers it later."


class GetStep(QWidget):
    done = Signal()
    skipped = Signal()  # to the main window at once
    brought = Signal()  # settings and characters of an earlier copy are here now

    def __init__(
        self, work: ModelWork, settings: SettingsStore, earlier: EarlierCopy, project_root: Path
    ):
        super().__init__()
        self._work = work
        self._settings = settings
        self._project_root = project_root
        self._earlier = earlier
        self._is_bringing = False
        self._wanted: set[str] | None = None  # what the user chose; None until the first look
        self._getting: list[Item] = []  # with everything the chosen ones need
        self._lines: dict[str, GetLine] = {}
        self._title = text("", "huge")
        self._folder = TextField("Folder for AI models")
        self._folder.line.setReadOnly(True)
        self._space = text("", "muted")
        self._browse = button("Browse…", self._choose_folder, Look.TONAL, Drawing.FOLDER)
        self._message = Banner("", Tone.BAD)
        self._message.hide()
        self._groups = {True: column(gap=0), False: column(gap=0)}  # by "is it needed"
        self._total = text("", "muted", wrap=True)
        self._later = button("Skip for now", self.skipped.emit, Look.TEXT)
        self._meanwhile = button("Look around meanwhile", self.skipped.emit, Look.TEXT)
        self._get = button("Continue", self._get_or_go_on, Look.FILLED)
        self._choices = QWidget()
        self._choices.setLayout(self._body())
        actions = column(ProgressPanel(work), self._message, gap=12)
        actions.addLayout(self._buttons())
        self.setLayout(
            step_page(self._title, text(NOTE, "muted"), column(self._choices), actions, WIDEST)
        )
        earlier.busy.connect(self._show_bringing)
        earlier.brought.connect(self._use_earlier)
        work.changed.connect(self._refresh)
        self._refresh()

    def look(self) -> None:
        """Look at what is here, and choose what is missing."""
        self._wanted = None
        self._work.refresh()

    def _body(self) -> QLayout:
        folder = column(gap=12)
        folder.addLayout(
            row(text("Where should the AI models be kept?", "heading"), None, self._space)
        )
        note = "They are large. You can choose another drive before anything is downloaded."
        folder.addWidget(text(note, "muted", wrap=True))
        folder.addLayout(row(self._folder, self._browse, gap=12))
        body = column(Card(folder), gap=16)
        for title, required in (("Needed", True), ("Optional", False)):
            card = Card(self._groups[required])
            card.layout().setContentsMargins(0, 8, 0, 8)
            body.addLayout(column(text(title, "section"), card))
        body.addWidget(self._earlier)
        body.addStretch(1)
        return body

    def _buttons(self) -> QLayout:
        buttons = row(self._total, self._later, self._meanwhile, self._get)
        buttons.insertStretch(1, 1)
        buttons.setStretch(0, 100)
        return buttons

    def _refresh(self) -> None:
        statuses = self._work.statuses
        if [each.item.id for each in statuses] != list(self._lines):
            self._build_lines(statuses)
        if self._wanted is None and statuses:
            self._wanted = {each.item.id for each in statuses if _is_chosen_at_first(each)}
        wanted = self._wanted or set()
        wanted -= {each.item.id for each in statuses if is_here(each)}
        self._getting = self._work.with_needs(sorted(wanted)) if wanted else []
        getting = {item.id for item in self._getting}
        for each in statuses:
            self._lines[each.item.id].show_state(
                each, each.item.id in wanted, each.item.id in getting
            )
        self._show_folder()
        self._show_title(statuses)
        self._show_actions()

    def _build_lines(self, statuses: list[ItemStatus]) -> None:
        for lines in self._groups.values():
            empty(lines)
        self._lines = {}
        for each in statuses:
            line = GetLine(each)
            line.chosen.connect(self._choose)
            self._lines[each.item.id] = line
            self._groups[each.item.required].addWidget(line)

    def _show_folder(self) -> None:
        folder = ai_folder.ai_folder(self._settings.load(), self._project_root).path
        self._folder.set_text(str(folder))
        self._folder.line.setCursorPosition(0)
        self._folder.setToolTip(str(folder))
        free = self._work.free_bytes()
        self._space.setText(
            "This folder cannot be reached now." if free is None else f"{size_words(free)} free."
        )

    def _show_title(self, statuses: list[ItemStatus]) -> None:
        missing = [each for each in statuses if each.item.required and not is_here(each)]
        if self._work.is_working:
            self._title.setText("Downloading")
        elif statuses and not missing:
            self._title.setText("Everything needed is here")
        else:
            self._title.setText("What the app needs")

    def _show_actions(self) -> None:
        idle, chosen = not self._work.is_working, bool(self._getting)
        fits = self._work.fits(self._getting)
        self._choices.setEnabled(idle and not self._is_bringing)
        self._later.setVisible(idle and chosen)
        self._later.setEnabled(not self._is_bringing)
        self._meanwhile.setVisible(not idle)
        self._get.setVisible(idle)
        self._get.setEnabled(fits and not self._is_bringing)
        self._get.setText(download_words(self._getting) if chosen else "Continue")
        words = f"This needs {disk_words(self._getting)}."
        if not fits:
            words += " There is not enough free space. Choose another drive, or fewer items."
        self._total.setText(words)
        self._total.setVisible(idle and chosen)

    def _choose(self, item: Item, wanted: bool) -> None:
        self._message.hide()
        if wanted and agrees_to_limits(item, self):
            self._wanted.add(item.id)
        else:
            self._wanted.discard(item.id)
        self._refresh()

    def _get_or_go_on(self) -> None:
        self._message.hide()
        if self._getting:
            self._try(lambda: self._work.install(self._getting))
        else:
            self.done.emit()

    def _choose_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Where should the AI models be kept?")
        if chosen:
            self._message.hide()
            folder = place_for_models(Path(chosen), set(self._lines))
            self._try(lambda: self._settings.change(ai_folder.SETTING, str(folder)))
            self.look()

    def _try(self, change: Callable[[], object]) -> None:
        try:
            change()
        except AppError as error:
            self._message.show_words(error_words(error), Tone.BAD)
            self._message.show()

    def _show_bringing(self, busy: bool) -> None:
        self._is_bringing = busy
        self._refresh()

    def _use_earlier(self) -> None:
        self.look()
        self.brought.emit()


def place_for_models(chosen: Path, ids: set[str]) -> Path:
    """A folder with other things in it gets a new folder inside, so that nothing is mixed."""
    if chosen.name == ai_folder.USUAL_NAME:
        return chosen
    try:
        names = {each.name for each in chosen.iterdir()}
    except OSError:
        return chosen
    return chosen if not names or names & ids else chosen / ai_folder.USUAL_NAME


def _is_chosen_at_first(status: ItemStatus) -> bool:
    """What is needed, and what was stopped halfway. Never something with a limit."""
    if status.item.needs_agreement:
        return False
    is_missing = status.state is State.MISSING
    return (status.item.required and is_missing) or status.state is State.INCOMPLETE
