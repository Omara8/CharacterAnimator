"""The whole window put together, with its own settings and folders, never shown on the screen."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtWidgets import QApplication, QPushButton

from characteranimator.app.job_events import JobRequest
from characteranimator.app.settings_store import SettingsStore
from characteranimator.service import client
from characteranimator.service.together import Together
from characteranimator.window import launch
from characteranimator.window.first_start import FirstStartWindow
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.launch import DesktopApp, settings_are_usable
from characteranimator.window.main_window import MainWindow
from characteranimator.window.material import dialogs
from characteranimator.window.voice_settings import VoiceSettingsCard
from fake_live import FakeLive


@pytest.fixture
def live():
    return FakeLive()


@pytest.fixture
def app(tmp_path, monkeypatch, live):
    qt = QApplication.instance() or QApplication([])
    monkeypatch.setattr(HealthMonitor, "check_all", lambda _self: None)
    monkeypatch.setattr(VoiceSettingsCard, "look", lambda _self: None)
    monkeypatch.setattr(client, "LiveClient", lambda: live)
    monkeypatch.setattr(launch, "LIVE_IS_SUPPORTED", True)
    monkeypatch.setattr(Together, "is_on", lambda _self: False)
    (tmp_path / "config.yaml").write_text("first_start_done: true\n", encoding="utf-8")
    app = DesktopApp(tmp_path)
    app.start()
    yield app
    app.close()
    qt.processEvents()


def page(app, title):
    return next(screen.page for screen in app._window._screens if screen.title == title)


def test_every_screen_and_every_tab_opens(app):
    titles = [screen.title for screen in app._window._screens]
    assert titles == [
        "Videos",
        "Characters",
        "Voices",
        "Live",
        "Voice modulation",
        "Hotkeys",
        "Health Check",
        "Settings",
    ]
    for screen in app._window._screens:
        app._window.open_screen(screen)
    settings = page(app, "Settings")
    for place, tab in enumerate(settings._tabs.findChildren(QPushButton)):
        tab.click()
        assert settings._pages.currentIndex() == place
    app._services.videos.create("clip")
    videos = page(app, "Videos")
    videos._open("clip")
    tabs = videos._video._tabs.findChildren(QPushButton)
    assert [tab.text() for tab in tabs] == [
        "Character",
        "Voice",
        "Script",
        "Look",
        "Preview",
        "Make",
    ]
    for tab in tabs:
        tab.click()
        assert tab.isChecked()


def test_without_support_there_is_no_live_screen(app, monkeypatch):
    monkeypatch.setattr(launch, "LIVE_IS_SUPPORTED", False)
    app._replace_window(app._open_main_window)
    titles = [screen.title for screen in app._window._screens]
    assert titles == [
        "Videos",
        "Characters",
        "Voices",
        "Voice modulation",
        "Health Check",
        "Settings",
    ]


def test_closing_the_app_leaves_the_live_character_alone(app, live):
    app._window.open_screen(next(s for s in app._window._screens if s.title == "Live"))
    live.start("ada")
    app._end_main_window_work()
    app._window.close()
    assert live.now and live.asked == [("start", "ada")]


def test_another_videos_folder_gives_a_new_window_with_those_videos(app, tmp_path):
    (tmp_path / "elsewhere" / "trip").mkdir(parents=True)
    before = app._window
    app._settings.change("videos_folder", str(tmp_path / "elsewhere"))
    page(app, "Settings").videos_folder_changed.emit()
    assert isinstance(app._window, MainWindow) and app._window is not before
    assert app._services.videos.folder("trip") == tmp_path / "elsewhere" / "trip"


def test_the_first_start_can_be_run_again_and_ended(app):
    page(app, "Settings").first_start_wanted.emit()
    assert isinstance(app._window, FirstStartWindow)
    app._window._finish()
    assert isinstance(app._window, MainWindow)
    app._services.videos.create("clip")
    assert app._services.jobs.submit(JobRequest("clip"))


@pytest.mark.parametrize("agreed", [True, False])
def test_damaged_settings_are_only_replaced_when_the_user_agrees(tmp_path, monkeypatch, agreed):
    file = tmp_path / "config.yaml"
    file.write_text("puppet: [", encoding="utf-8")
    monkeypatch.setattr(dialogs, "ask", lambda *_: agreed)
    assert settings_are_usable(SettingsStore(file)) is agreed
    assert file.exists() is not agreed
