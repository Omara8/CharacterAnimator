"""The Settings screen: one tab for each group of settings."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.jobs import JobRunner
from characteranimator.app.models_in_use import ModelsInUse
from characteranimator.app.settings_places import AiPlace, VideosFolder
from characteranimator.app.settings_store import SettingsStore
from characteranimator.window.background import Background
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.tabs import Tabs
from characteranimator.window.models_section import ModelsSection
from characteranimator.window.models_work import ModelWork
from characteranimator.window.settings_about import AboutSection
from characteranimator.window.settings_defaults import DefaultsSection
from characteranimator.window.settings_folders import FoldersSection
from characteranimator.window.settings_parts import SettingsSaver, at_most_wide, fill_page
from characteranimator.window.settings_speech import SpeechSection
from characteranimator.window.settings_tools import ToolsSection
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column

# Whoever listens may replace this whole screen, so the click that asked must end first.
LATER = Qt.ConnectionType.QueuedConnection


class SettingsPage(QWidget):
    videos_folder_changed = Signal()  # the list of videos must be built again
    first_start_wanted = Signal()
    _may_start_again = Signal()

    def __init__(
        self,
        voice: QWidget,
        settings: SettingsStore,
        characters: CharacterLibrary,
        jobs: JobRunner,
        monitor: HealthMonitor,
        models: ModelWork,
        background: Background,
        project_root: Path,
    ):
        """`voice` asks the voice engine what it has when it is shown."""
        super().__init__()
        self.setProperty("role", "page")
        self._folder = VideosFolder(settings, jobs, project_root)
        self._saver = SettingsSaver(settings)
        self._saver.refused.connect(self._show_refusal)
        self._message = Banner("", Tone.BAD)
        self._message.hide()
        voice_page = QWidget()
        fill_page(voice_page, voice)
        ai_place = AiPlace(settings, jobs, project_root)
        self._monitor, self._models = monitor, models
        self._speech = SpeechSection(settings, self._saver, background, project_root)
        self._folders = folders = FoldersSection(
            settings, self._saver, self._folder, ai_place, models.refuse_while_working
        )
        folders.videos_folder_changed.connect(self.videos_folder_changed, LATER)
        folders.ai_folder_changed.connect(self._use_other_models)
        models.files_changed.connect(self._look_again)
        self._may_start_again.connect(self.first_start_wanted, LATER)
        sections = {
            "New videos": DefaultsSection(settings, self._saver, characters),
            "Voice": voice_page,
            "Hearing the words": self._speech,
            "Models": ModelsSection(
                models,
                self._saver,
                ai_place.refuse_while_busy,
                ModelsInUse(settings, project_root),
            ),
            "Folder and size": folders,
            "Programs": ToolsSection(settings, self._saver, monitor),
            "About": AboutSection(characters, self._ask_first_start),
        }
        self._pages = PageStack()
        for section in sections.values():
            self._pages.addWidget(section)
        self._tabs = Tabs(list(sections))
        self._tabs.picked.connect(self._open)
        self._pages.currentChanged.connect(self._tabs.choose)
        layout = column(self._tabs, gap=16)
        layout.setContentsMargins(24, 8, 16, 0)
        layout.addLayout(at_most_wide(self._message))
        layout.addWidget(self._pages, 1)
        self.setLayout(layout)

    def _open(self, index: int) -> None:
        self._message.hide()
        self._pages.show_page(self._pages.widget(index))

    def _show_refusal(self, words: str) -> None:
        """No words means that the change was saved."""
        self._message.show_words(words, Tone.BAD)
        self._message.setVisible(bool(words))

    def _use_other_models(self) -> None:
        self._models.refresh()
        self._look_again()

    def _look_again(self) -> None:
        """The files in the folder for AI models, or the folder itself, are other ones."""
        self._monitor.check_all()
        self._folders.refresh()
        self._speech.refresh()

    def _ask_first_start(self) -> None:
        self._saver.run(self._start_again)

    def _start_again(self) -> None:
        self._folder.refuse_while_busy()
        self._may_start_again.emit()
