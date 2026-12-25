"""The last step of the first start: where videos go, and the first character."""

import shutil
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QWidget

from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import videos_dir
from characteranimator.window.background import Background
from characteranimator.window.file_drop import FileDrop
from characteranimator.window.first_start_page import step_page
from characteranimator.window.guide_dialog import show_character_guide
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.fields import TextField
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words, row, text

WIDEST = 840
DROP_HEIGHT = 168
GIGABYTE = 1024**3


class SetupStep(QWidget):
    done = Signal()

    def __init__(
        self,
        settings: SettingsStore,
        characters: CharacterLibrary,
        background: Background,
        project_root: Path,
    ):
        super().__init__()
        self._settings = settings
        self._characters = characters
        self._background = background
        self._project_root = project_root
        self._first_folder = Path()
        self._folder = TextField("Folder for videos")
        self._folder.line.setReadOnly(True)
        self._space = text("", "muted")
        self._drop = FileDrop(
            (".glb",),
            "Drop a .glb file here",
            "One file that holds a 3D character.",
            button("Browse…", self._browse_character, Look.TONAL, Drawing.FOLDER),
        )
        self._drop.dropped.connect(self._add_character)
        self._added_name = text("", "heading")
        self._added_note = text("", "muted", wrap=True)
        self._places = PageStack(scheme.SURFACE_CONTAINER_LOW)
        self._places.setMinimumHeight(DROP_HEIGHT)
        self._places.addWidget(self._drop)
        self._places.addWidget(self._added_view())
        self._message = Banner("", Tone.BAD)
        self._message.hide()
        self._start = button("Start", self._finish, Look.FILLED)
        body = column(self._folder_card(), self._character_card(), self._message, None, gap=16)
        self.setLayout(
            step_page(
                text("Your PC is ready", "huge"),
                text("Two small things, then you can make your first video.", "muted"),
                body,
                row(None, self._start),
                WIDEST,
            )
        )
        self.look()

    def look(self) -> None:
        """Show what the settings and the characters are now."""
        self._first_folder = videos_dir(self._settings.load(), self._project_root)
        self._folder.set_text(str(self._first_folder))
        self._show_space()
        self._show_library()

    def _folder_card(self) -> QWidget:
        browse = button("Browse…", self._browse_folder, Look.TONAL, Drawing.FOLDER)
        layout = column(gap=12)
        layout.addLayout(row(text("Where should videos be saved?", "heading"), None, self._space))
        layout.addLayout(row(self._folder, browse, gap=12))
        return Card(layout)

    def _character_card(self) -> QWidget:
        guide = button(
            "How to make your own character",
            lambda: show_character_guide(self),
            Look.TEXT,
        )
        layout = column(gap=12)
        layout.addLayout(row(text("Your first character", "heading"), None, guide))
        layout.addWidget(self._places)
        return Card(layout)

    def _added_view(self) -> QWidget:
        another = button(
            "Add another character",
            lambda: self._places.show_page(self._drop),
            drawing=Drawing.PLUS,
        )
        layout = column(self._added_name, self._added_note)
        layout.addSpacing(8)
        layout.addLayout(row(another, None))
        layout.addStretch(1)
        view = QWidget()
        view.setLayout(layout)
        return view

    def _show_library(self) -> None:
        characters = self._characters.all()
        self._start.setText("Start" if characters else "Skip, add one later")
        if characters:
            count = len(characters)
            title = "1 character is ready" if count == 1 else f"{count} characters are ready"
            names = ", ".join(character.name for character in characters)
            self._show_added(title, names)

    def _show_added(self, title: str, note: str) -> None:
        self._added_name.setText(title)
        self._added_note.setText(note)
        self._places.show_page(self._places.widget(1))

    def _browse_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Where should videos be saved?")
        if chosen:
            self._folder.set_text(str(Path(chosen)))
            self._show_space()

    def _show_space(self) -> None:
        folder = Path(self._folder.text())
        existing = next((p for p in (folder, *folder.parents) if p.exists()), None)
        free = f"{shutil.disk_usage(existing).free / GIGABYTE:,.0f} GB free." if existing else ""
        self._space.setText(free)

    def _browse_character(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Choose a 3D character", filter="3D characters (*.glb)"
        )
        if chosen:
            self._add_character(Path(chosen))

    def _add_character(self, file: Path) -> None:
        self._message.show_words(f"Checking {file.name}…", Tone.ACTIVE)
        self._message.show()
        self._drop.setEnabled(False)
        self._start.setEnabled(False)
        self._background.run(
            lambda: self._characters.add_model(file), self._character_added, self._show_error
        )

    def _character_added(self, character: Character) -> None:
        self._message.hide()
        self._drop.setEnabled(True)
        self._start.setEnabled(True)
        self._start.setText("Start")
        self._show_added(f"{character.name} was added", "It is used for your new videos.")
        self._save(lambda: self._settings.change("puppet", character.id))

    def _finish(self) -> None:
        folder = Path(self._folder.text())
        if folder != self._first_folder and not self._save(
            lambda: self._settings.change("videos_folder", str(folder))
        ):
            return
        self.done.emit()

    def _save(self, change) -> bool:
        try:
            change()
        except AppError as error:
            self._show_error(error)
            return False
        return True

    def _show_error(self, error: Exception) -> None:
        self._drop.setEnabled(True)
        self._start.setEnabled(True)
        self._message.show_words(error_words(error), Tone.BAD)
        self._message.show()
