"""Offers a download in the place where something is missing, so that nobody has to look for it."""

from collections.abc import Callable

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.downloads.items import Item, ItemStatus
from characteranimator.window.folding import Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.models_progress import ProgressPanel
from characteranimator.window.models_words import disk_words, download_words, is_here, size_words
from characteranimator.window.models_work import ModelWork
from characteranimator.window.settings_parts import card
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words, row, text

VOICE = "qwen3-tts-1.7b"  # the voice model that a new user gets
DIALOG_WIDTH = 520

Wanted = Callable[[list[ItemStatus]], set[str]]


def needed_for_videos(statuses: list[ItemStatus]) -> set[str]:
    return {each.item.id for each in statuses if each.item.required}


def needed_for_a_voice(statuses: list[ItemStatus]) -> set[str]:
    """A copied voice also needs what every video needs: its sample is converted and heard."""
    return needed_for_videos(statuses) | {VOICE}


class GetHere(QWidget):
    """Hidden while everything that `wanted` names is here."""

    def __init__(self, work: ModelWork, wanted: Wanted, title: str, note: str):
        super().__init__()
        self._work = work
        self._wanted = wanted
        self._getting: list[Item] = []
        self._names = text("", wrap=True)
        self._size = text("", "muted", wrap=True)
        self._get = button("", self._download, Look.FILLED, Drawing.DOWNLOAD)
        self._problem = Notice(Tone.BAD, gap=12)
        self._offer = QWidget()
        line = row(gap=16)
        line.addLayout(column(self._names, self._size, gap=4), 1)
        line.addWidget(self._get)
        self._offer.setLayout(line)
        inside = column(self._offer, ProgressPanel(work), self._problem, gap=12)
        self.setLayout(column(card(title, note, inside)))
        work.changed.connect(self.refresh)
        self.refresh()

    @property
    def is_needed(self) -> bool:
        return bool(self._getting)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not event.spontaneous() and not self._work.statuses:
            self._work.refresh()

    def refresh(self) -> None:
        statuses = self._work.statuses
        wanted = self._wanted(statuses)
        missing = [each for each in statuses if each.item.id in wanted and not is_here(each)]
        self._getting = self._work.with_needs(each.item.id for each in missing) if missing else []
        self._names.setText(", ".join(item.name for item in self._getting))
        self._offer.setVisible(not self._work.is_working)
        self._show_size()
        if self.parentWidget() or not self.is_needed:  # without a parent it would be a window
            self.setVisible(self.is_needed)

    def _show_size(self) -> None:
        can_get = all(item.download_bytes for item in self._getting)
        fits = self._work.fits(self._getting)
        self._get.setVisible(can_get)
        self._get.setEnabled(fits)
        self._get.setText(download_words(self._getting))
        free = self._work.free_bytes()
        words = f"Needs {disk_words(self._getting)}"
        if free is not None:
            words += f", {size_words(free)} free"
        if not can_get:
            words = "This cannot be downloaded for this kind of computer"
        elif not fits:
            words += ". Make room, or choose another drive in Settings, under Folder and size"
        self._size.setText(f"{words}.")

    def _download(self) -> None:
        self._problem.leave()
        try:
            self._work.install(self._getting)
        except AppError as error:
            self._problem.say(error_words(error), Tone.BAD)


class GetDialog(Dialog):
    """Closing it does not stop a download."""

    def __init__(self, work: ModelWork, parent: QWidget):
        super().__init__("What the app still needs", parent)
        self.set_sheet_width(DIALOG_WIDTH)
        self._work = work
        note = "Downloaded once. Then the app works without the internet."
        self._get = GetHere(work, needed_for_videos, "To make videos", note)
        self.content.addWidget(self._get)
        self._get.refresh()
        self.add_action(button("Close", self.reject, Look.TEXT))
        work.changed.connect(self._close_when_done)

    @property
    def is_needed(self) -> bool:
        return self._get.is_needed

    def _close_when_done(self) -> None:
        if not self._work.is_working and not self._get.is_needed:
            self.accept()
