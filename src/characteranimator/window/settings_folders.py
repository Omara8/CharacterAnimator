"""Settings: where videos and AI models are, and the size and frame rate of videos."""

import shutil
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QWidget

from characteranimator.app.settings_model import problems_in
from characteranimator.app.settings_places import AiPlace, VideosFolder
from characteranimator.app.settings_store import SettingsStore
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.fields import TextField
from characteranimator.window.settings_parts import (
    SettingsSaver,
    ValueList,
    card,
    fill_page,
    setting_line,
)
from characteranimator.window.widgets import button, open_outside, row, text

GIGABYTE = 1024**3
TIMES = " × "
SIZES = ("1920 × 1080", "3840 × 2160")
FRAME_RATES = {60: "60 a second (recommended)", 30: "30 a second"}


class FoldersSection(QWidget):
    videos_folder_changed = Signal()
    ai_folder_changed = Signal()

    def __init__(
        self,
        settings: SettingsStore,
        saver: SettingsSaver,
        folder: VideosFolder,
        ai_place: AiPlace,
        refuse_while_downloading: Callable[[], None],
    ):
        """`refuse_while_downloading` raises an AppError while the AI folder is written to."""
        super().__init__()
        self._settings = settings
        self._saver = saver
        self._folder = folder
        self._ai_place = ai_place
        self._refuse_while_downloading = refuse_while_downloading
        self._path, self._space = _path_field("Videos folder"), text("", "muted")
        self._ai_path, self._ai_state = _path_field("AI models folder"), text("", "muted")
        self._size = ValueList({words: words for words in SIZES})
        self._size.picked.connect(lambda words: self._save_size(*words.split(TIMES)))
        self._width = TextField("Width", room_for_error=True)
        self._height = TextField("Height", room_for_error=True)
        for field in (self._width, self._height):
            field.line.returnPressed.connect(self._use_typed_size)
        self._rate = ValueList(FRAME_RATES)
        self._rate.picked.connect(lambda rate: saver.change("output.fps", rate))
        fill_page(self, self._folder_card(), self._ai_card(), self._size_card(), self._rate_card())
        saver.settled.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        _show_path(self._path, self._folder.path)
        self._space.setText(_free_space(self._folder.path))
        _show_path(self._ai_path, self._ai_place.path)
        engine = "" if self._ai_place.has_engine else "There is no voice engine in it. "
        self._ai_state.setText(engine + _free_space(self._ai_place.path))
        output = self._settings.effective().output
        size = f"{output.width}{TIMES}{output.height}"
        self._size.choose(size, size)
        for field, value in ((self._width, output.width), (self._height, output.height)):
            field.set_text(str(value))
            field.set_error("")
        self._rate.choose(output.fps, f"{output.fps} a second")

    def _folder_card(self) -> QWidget:
        buttons = row(
            self._space,
            None,
            button("Open folder", lambda: open_outside(self._folder.path), Look.TEXT),
            button("Browse…", self._browse, Look.TONAL),
            gap=8,
        )
        return card(
            "Where videos are saved",
            "Each video gets its own folder. When you choose another place, the videos you "
            "already have stay in the old one.",
            self._path,
            buttons,
        )

    def _ai_card(self) -> QWidget:
        buttons = row(
            self._ai_state,
            None,
            button("Open folder", lambda: open_outside(self._ai_place.path), Look.TEXT),
            button("Browse…", self._browse_ai, Look.TONAL),
            gap=8,
        )
        return card(
            "Where the AI models are",
            "The voice engine, and the models that speak and hear the words. To move them, close "
            "this app, move the whole folder, then open the app again and choose it here.",
            self._ai_path,
            buttons,
        )

    def _size_card(self) -> QWidget:
        typed = row(self._width, self._height, gap=16)
        return card(
            "Size of the video",
            "Changing the size or the frames means that finished videos are made again "
            "the next time you press Make.",
            setting_line("Usual sizes", "", self._size),
            text("Another size", "name"),
            typed,
            row(None, button("Use this size", self._use_typed_size)),
        )

    def _rate_card(self) -> QWidget:
        return card(
            "Frames",
            "",
            setting_line(
                "How many a second", "60 is smoother. 30 has half the frames to draw.", self._rate
            ),
        )

    def _use_typed_size(self) -> None:
        width, height = self._width.text(), self._height.text()
        refused = {
            field: _why_refused(name, typed)
            for field, name, typed in (
                (self._width, "width", width),
                (self._height, "height", height),
            )
        }
        if any(refused.values()):
            self.refresh()
            for field, words in refused.items():
                field.set_error(words)
        else:
            self._save_size(width, height)

    def _save_size(self, width: str, height: str) -> None:
        """Both at once, so a video is never made in half of a new size."""
        self._saver.change("output", {"width": int(width), "height": int(height)})

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Where should videos be saved?")
        if chosen:
            self._saver.run(lambda: self._move_to(Path(chosen)))

    def _move_to(self, folder: Path) -> None:
        if self._folder.move_to(folder):
            self.videos_folder_changed.emit()

    def _browse_ai(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Where are the AI models?")
        if chosen:
            self._saver.run(lambda: self._use_ai(Path(chosen)))

    def _use_ai(self, folder: Path) -> None:
        self._refuse_while_downloading()
        if self._ai_place.move_to(folder):
            self.ai_folder_changed.emit()


def _path_field(name: str) -> TextField:
    field = TextField(name)
    field.line.setReadOnly(True)
    return field


def _show_path(field: TextField, folder: Path) -> None:
    field.set_text(str(folder))
    field.line.setCursorPosition(0)
    field.setToolTip(str(folder))


def _why_refused(name: str, typed: str) -> str:
    """What is wrong with a typed width or height. The field itself shows the old value again."""
    try:
        value: int | str = int(typed)
    except ValueError:
        value = typed
    problems = problems_in({"output": {name: value}})
    if not problems:
        return ""
    return f"{problems[0]}, not {typed}" if typed else problems[0]


def _free_space(folder: Path) -> str:
    existing = next((place for place in (folder, *folder.parents) if place.exists()), None)
    if existing is None:
        return "This folder cannot be reached now."
    return f"{shutil.disk_usage(existing).free / GIGABYTE:,.0f} GB free."
