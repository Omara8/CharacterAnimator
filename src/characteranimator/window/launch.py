"""Starts the desktop app and joins its parts."""

import multiprocessing
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

from characteranimator.ai_folder import ai_folder
from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.carry_over import CarryOver
from characteranimator.app.character_choice import CharacterChoice
from characteranimator.app.deleted_voices import DeletedVoices
from characteranimator.app.errors import AppError
from characteranimator.app.health import HealthService
from characteranimator.app.portraits import Portraits
from characteranimator.app.preset_uses import PresetUses
from characteranimator.app.services import AppServices, build_characters, build_services
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.tidying import tidy
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.video_needs import VideoNeeds
from characteranimator.app.video_stills import VideoStills
from characteranimator.app.voice_keeping import UsualVoice, VideoVoice
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.app.voice_use import VoiceUse
from characteranimator.app.voices import VoiceService
from characteranimator.config import PROJECT_ROOT
from characteranimator.downloads.service import DownloadService
from characteranimator.performance.character_check import check_character
from characteranimator.performance.tags import Tag, camera_tags, own_tags
from characteranimator.portrait import draw_portrait
from characteranimator.service.support import LIVE_IS_SUPPORTED
from characteranimator.voices.own_engine import SHARED_ENGINE
from characteranimator.window.background import Background
from characteranimator.window.character_tab import CharacterTab
from characteranimator.window.characters_page import CharactersPage
from characteranimator.window.faces import Faces
from characteranimator.window.first_start import FirstStartWindow
from characteranimator.window.first_start_before import EarlierCopy
from characteranimator.window.first_start_get import GetStep
from characteranimator.window.first_start_setup import SetupStep
from characteranimator.window.get_here import GetDialog
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.health_page import HealthPage
from characteranimator.window.icons import Drawing
from characteranimator.window.job_bar import JobBar, JobEvents
from characteranimator.window.layered_building import build_layered_page
from characteranimator.window.layered_page import LayeredPage
from characteranimator.window.live_preset import LivePreset
from characteranimator.window.look import apply_look
from characteranimator.window.main_window import MainWindow, Screen
from characteranimator.window.make_tab import MakeTab
from characteranimator.window.material import dialogs
from characteranimator.window.models_work import ModelWork
from characteranimator.window.modulation_page import ModulationPage
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.preview_tab import PreviewTab
from characteranimator.window.puppet_screen import PuppetScreen
from characteranimator.window.script_tab import ScriptTab
from characteranimator.window.settings_page import SettingsPage
from characteranimator.window.style_tab import StyleTab
from characteranimator.window.taskbar import use_own_button
from characteranimator.window.try_sound import TrySound
from characteranimator.window.video_page import VideoPage
from characteranimator.window.videos_page import VideosPage
from characteranimator.window.videos_screen import VideosScreen
from characteranimator.window.voice_preset_card import VoicePresetCard
from characteranimator.window.voice_settings import VoiceSettingsCard
from characteranimator.window.voice_tab import VoiceTab
from characteranimator.window.voices_page import VoicesPage

if TYPE_CHECKING:
    from characteranimator.service.client import LiveClient

CHARACTERS, HOTKEYS = "Characters", "Hotkeys"
# A page that is still gliding in must not change its size in the middle of that.
LATER = Qt.ConnectionType.QueuedConnection


class DesktopApp:
    def __init__(self, project_root: Path):
        self._project_root = project_root
        self._settings = SettingsStore(project_root / "config.yaml")
        self._background = Background()
        self._monitor = HealthMonitor(HealthService(self._settings, project_root), self._background)
        self._models = ModelWork(
            DownloadService(self._settings, project_root),
            self._background,
            SHARED_ENGINE.stop_unused,
        )
        self._events = JobEvents()
        self._services: AppServices | None = None
        self._window: FirstStartWindow | MainWindow | None = None
        self._window_work: Background | None = None  # belongs to the main window only
        self._puppets: PuppetScreen | None = None
        self._sounds: list[TrySound] = []  # of the main window

    def start(self) -> None:
        if self._settings.effective().first_start_done:
            self._open_main_window()
            self._monitor.check_all()
        else:
            self._open_first_start()
        self._background.run(
            lambda: tidy(self._settings, self._project_root), lambda _: None, lambda _error: None
        )

    def close(self) -> None:
        self._models.stop()
        self._end_main_window_work()
        self._background.close()

    def _end_main_window_work(self) -> None:
        if self._services:
            self._services.jobs.close()
            self._window_work.close()
            self._puppets.close_puppet()
            for sound in self._sounds:
                sound.close()
            self._sounds = []
            self._services = None

    def _replace_window(self, open_next: Callable[[], None]) -> None:
        """The next window comes up before the old one goes, so the app never seems to vanish."""
        old = self._window
        old.closed.disconnect()
        self._end_main_window_work()
        open_next()
        old.close()
        old.deleteLater()

    def _open_first_start(self) -> None:
        characters = build_characters(self._project_root, self._settings, check_character)
        setup = SetupStep(self._settings, characters, self._background, self._project_root)
        earlier = EarlierCopy(CarryOver(self._project_root), self._background)
        get = GetStep(self._models, self._settings, earlier, self._project_root)
        self._window = FirstStartWindow(self._monitor, get, setup)
        self._window.finished.connect(self._end_first_start)
        self._window.closed.connect(QApplication.quit)
        self._window.show()

    def _videos_screen(self) -> VideosScreen:
        services = self._services
        videos, work = services.videos, self._window_work
        choices = VideoChoices(videos, self._settings)
        needs = VideoNeeds(
            videos,
            choices,
            services.characters,
            lambda: ai_folder(self._settings.load(), self._project_root),
        )
        voice = VideoVoice(choices, UsualVoice(self._settings))
        voices = VoiceService(SHARED_ENGINE, self._settings, self._project_root)
        cameras = CameraLibrary(self._settings)

        def extra_tags(video: str) -> list[Tag]:
            own = services.characters.own_moves(choices.character(video))
            return [*camera_tags(cameras.all), *own_tags(own)]

        needs_cards = [NeedsCard(needs.of, self._models) for _ in range(2)]
        page = VideoPage(
            videos,
            needs,
            CharacterTab(
                videos,
                choices,
                services.characters,
                self._settings,
                Portraits(draw_portrait),
                work,
            ),
            VoiceTab(
                videos,
                needs,
                voice,
                VoiceSettingsCard(voice, voices, work, self._models, is_short=True),
                self._project_root / "voices",
                VoicePresetCard(choices, PresetLibrary(self._settings)),
            ),
            ScriptTab(videos, extra_tags),
            StyleTab(choices, services.characters, cameras),
            PreviewTab(videos, choices, services.jobs, self._events, work, needs_cards[0]),
            MakeTab(videos, services.jobs, self._events, work, needs_cards[1]),
            needs_cards,
        )
        page.puppet_wanted.connect(self._make_puppet)
        stills = VideoStills(self._settings, self._project_root)
        list_of_videos = VideosPage(videos, services.layered, services.jobs, work, stills)
        self._events.happened.connect(list_of_videos.job_happened)
        layered = services.layered.is_layered
        return VideosScreen(list_of_videos, page, self._layered_page(), layered)

    def _layered_page(self) -> LayeredPage:
        page = build_layered_page(
            self._services,
            self._settings,
            self._project_root,
            lambda: ai_folder(self._settings.load(), self._project_root),
            self._events,
            self._models,
            self._window_work,
            Faces(Portraits(draw_portrait), self._window_work),
            self._new_sound(),
        )
        page.puppet_wanted.connect(self._make_puppet)
        return page

    def _new_sound(self) -> TrySound:
        """Each page has its own, because one plays a single thing at a time."""
        self._sounds.append(TrySound())
        return self._sounds[-1]

    def _make_puppet(self) -> None:
        self._open_screen(CHARACTERS).page.make_puppet()

    def _open_screen(self, title: str) -> Screen:
        screen = next(each for each in self._window.screens if each.title == title)
        self._window.open_screen(screen)
        return screen

    def _offer_download(self, window: QWidget) -> bool:
        dialog = GetDialog(self._models, window)
        is_needed = dialog.is_needed
        if is_needed:
            dialog.exec()
        dialog.deleteLater()
        return is_needed

    def _end_first_start(self) -> None:
        self._settings.change("first_start_done", True)
        self._open_main_window()
        if not self._monitor.reports:
            self._monitor.check_all()

    def _settings_page(self) -> SettingsPage:
        voices = VoiceService(SHARED_ENGINE, self._settings, self._project_root)
        voice = VoiceSettingsCard(
            UsualVoice(self._settings), voices, self._window_work, self._models
        )
        page = SettingsPage(
            voice,
            self._settings,
            self._services.characters,
            self._services.jobs,
            self._monitor,
            self._models,
            self._window_work,
            self._project_root,
        )
        page.videos_folder_changed.connect(lambda: self._replace_window(self._open_main_window))
        page.first_start_wanted.connect(lambda: self._replace_window(self._open_first_start))
        return page

    def _collection_screens(self) -> list[Screen]:
        """The characters and the voices."""
        services, work = self._services, self._window_work
        voices = VoiceLibrary(self._project_root)
        use = VoiceUse(voices, services.characters, services.videos, self._settings, services.jobs)
        characters = CharactersPage(
            services.characters,
            CharacterChoice(services.characters, self._settings, services.videos, services.jobs),
            voices,
            use,
            Portraits(draw_portrait),
            draw_portrait,
            work,
            self._puppets,
        )
        return [
            Screen(
                CHARACTERS,
                "Your collection. Who appears is chosen in each video and in Live.",
                Drawing.PERSON,
                characters,
            ),
            Screen(
                "Voices",
                "Your voices to use again. Add a .wav once, give it a name, and pick it anywhere.",
                Drawing.SPEAKER,
                VoicesPage(voices, DeletedVoices(self._project_root), use, work),
            ),
        ]

    def _modulation_screen(self, client: "LiveClient | None") -> Screen:
        page = ModulationPage(
            PresetLibrary(self._settings),
            PresetUses(self._settings, self._services.videos),
            VoiceLibrary(self._project_root),
            LivePreset(client, self._window_work),
            self._new_sound(),
            self._settings.effective().live_microphone,
        )
        words = "Change how a voice sounds, in your videos and in Live. Works offline, without AI."
        return Screen("Voice modulation", words, Drawing.WAVES, page, lambda: True)

    def _live_screens(self) -> list[Screen]:
        """Only the voice presets where the live character cannot run; its parts are then not
        loaded either."""
        if not LIVE_IS_SUPPORTED:
            return [self._modulation_screen(None)]
        from characteranimator.service.client import LiveClient
        from characteranimator.window.live_building import build_hotkeys_page, build_live_page

        characters, work, client = self._services.characters, self._window_work, LiveClient()
        live = build_live_page(
            self._settings,
            characters,
            self._project_root,
            client,
            self._models,
            work,
            lambda: self._open_screen(HOTKEYS),
        )
        hotkeys = build_hotkeys_page(self._settings, characters, work)
        return [
            Screen(
                "Live",
                "Your character for Streamlabs and OBS. No AI: it follows your voice and your "
                "camera.",
                Drawing.MICROPHONE,
                live,
                lambda: True,
            ),
            self._modulation_screen(client),
            Screen(
                HOTKEYS,
                "Steer your live character while only Streamlabs or OBS is open.",
                Drawing.KEYBOARD,
                hotkeys,
                lambda: True,
            ),
        ]

    def _open_main_window(self) -> None:
        self._window_work = Background()
        self._services = build_services(
            self._project_root, check_character, self._events.happened.emit
        )
        self._services.jobs.refuse_new = self._models.refuse_while_replacing
        self._puppets = PuppetScreen(
            self._services.characters, lambda: self._settings.effective().output, self._window_work
        )
        health = Screen(
            "Health Check", "Can this PC make videos?", Drawing.PULSE, HealthPage(self._monitor)
        )
        videos = self._videos_screen()
        screens = [
            Screen(
                "Videos",
                "Everything you made",
                Drawing.VIDEO,
                videos,
                lambda: videos.shows_a_video,
            ),
            *self._collection_screens(),
            *self._live_screens(),
            health,
            Screen(
                "Settings",
                "Used until a video has its own choice",
                Drawing.SLIDERS,
                self._settings_page(),
            ),
        ]
        jobs = JobBar(self._events, self._services.jobs.stop)
        self._window = MainWindow(screens, health, self._monitor, jobs, self._offer_download)
        self._window.closed.connect(QApplication.quit)
        videos.currentChanged.connect(self._window.show_warning, LATER)
        self._window.show()
        self._models.refresh()


def settings_are_usable(settings: SettingsStore) -> bool:
    """When the settings file is damaged, offers to start with the defaults instead."""
    try:
        settings.effective()
    except AppError as error:
        if not dialogs.ask(
            None,
            "The settings cannot be read",
            f"{error}\n\nStart with the default settings? Your file is kept under another name.",
            "Use the defaults",
        ):
            return False
        settings.set_aside()
    return True


def main() -> None:
    multiprocessing.freeze_support()  # a packaged program starts itself again for each worker
    use_own_button()
    application = QApplication(sys.argv)
    application.setQuitOnLastWindowClosed(False)
    apply_look(application)
    if not settings_are_usable(SettingsStore(PROJECT_ROOT / "config.yaml")):
        return
    app = DesktopApp(PROJECT_ROOT)
    app.start()
    application.exec()
    app.close()
