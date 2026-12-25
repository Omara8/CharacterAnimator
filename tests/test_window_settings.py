"""The Settings screen, unseen, with a settings file of its own."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from fake_ai_folder import install_engine
from fake_downloads import FakeDownloads

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QPushButton

from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.credits import Credits
from characteranimator.app.health import HEALTH_ITEMS, HealthReport
from characteranimator.app.settings_speech import SpeechOverview
from characteranimator.app.settings_store import SettingsStore
from characteranimator.doctor.status import Status
from characteranimator.transcribing.models import SpeechModel
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.models_work import ModelWork
from characteranimator.window.settings_about import AboutSection
from characteranimator.window.settings_defaults import DefaultsSection
from characteranimator.window.settings_folders import FoldersSection
from characteranimator.window.settings_page import SettingsPage
from characteranimator.window.settings_speech import SpeechSection
from characteranimator.window.settings_tools import ToolsSection


class Now:
    """Does background work at once."""

    def run(self, work, then, _failed):
        then(work())


class FakeHealth:
    def __init__(self, settings):
        self._settings = settings

    def check(self, item):
        return HealthReport(item, Status.READY, f"found/{item.key}")

    def use_place(self, item, chosen):
        self._settings.change(item.place.setting, str(chosen))


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def world(tmp_path):
    settings = SettingsStore(tmp_path / "config.yaml")
    characters = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _: []})
    glb = tmp_path / "ada.glb"
    glb.write_bytes(b"glTF")
    characters.add_model(glb)
    jobs = SimpleNamespace(current=None, waiting=[])
    monitor = HealthMonitor(FakeHealth(settings), Now())
    voice = QLabel("the voice card", objectName="voice")
    models = ModelWork(FakeDownloads(), Now())
    page = SettingsPage(voice, settings, characters, jobs, monitor, models, Now(), tmp_path)

    def part(kind):
        return page.findChild(kind)

    return SimpleNamespace(
        page=page,
        monitor=monitor,
        models=models,
        part=part,
        settings=settings,
        characters=characters,
        jobs=jobs,
        folder=tmp_path,
    )


def press(widget, words):
    next(b for b in widget.findChildren(QPushButton) if b.text() == words).click()


def answer_folder(monkeypatch, folder: Path):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(folder))


def test_opening_settings_does_not_show_the_voice_which_would_start_its_engine(world):
    pages = world.page._pages
    voice = next(i for i in range(pages.count()) if pages.widget(i).findChild(QLabel, "voice"))
    assert pages.currentIndex() != voice


def test_a_new_videos_folder_is_saved_and_announced(world, monkeypatch):
    told = []
    world.page.videos_folder_changed.connect(lambda: told.append(True))
    answer_folder(monkeypatch, world.folder / "films")
    press(world.part(FoldersSection), "Browse…")
    QApplication.processEvents()
    assert told == [True]
    assert world.settings.value("videos_folder") == str(world.folder / "films")


def test_the_videos_folder_is_refused_while_a_video_is_made(world, monkeypatch):
    told = []
    world.page.videos_folder_changed.connect(lambda: told.append(True))
    world.jobs.current = "a job"
    answer_folder(monkeypatch, world.folder / "films")
    folders = world.part(FoldersSection)
    press(folders, "Browse…")
    QApplication.processEvents()
    assert (told, world.settings.load()) == ([], {})
    assert "A video is being made" in world.page._message.words
    assert folders._path.text() == str(world.folder / "videos")


def test_the_folder_for_ai_models_can_be_anywhere(world, monkeypatch):
    folders = world.part(FoldersSection)
    assert folders._ai_path.text() == str(world.folder / "AI Models")
    assert "no voice engine" in folders._ai_state.text()
    place = world.folder / "elsewhere"
    install_engine(place)
    answer_folder(monkeypatch, place)
    browse = [each for each in folders.findChildren(QPushButton) if each.text() == "Browse…"][1]
    world.jobs.current = "a job"
    browse.click()
    assert world.settings.load() == {}
    world.jobs.current = None
    checked = []
    world.monitor.checking.connect(checked.append)
    browse.click()
    assert "speech" in checked
    assert world.settings.value("ai_folder") == str(place)
    assert folders._ai_path.text() == str(place)
    assert "no voice engine" not in folders._ai_state.text()


def test_the_folder_for_ai_models_stays_while_something_is_downloaded(world, monkeypatch):
    world.models.is_working = True
    answer_folder(monkeypatch, world.folder / "elsewhere")
    folders = world.part(FoldersSection)
    [each for each in folders.findChildren(QPushButton) if each.text() == "Browse…"][1].click()
    assert "download is still busy" in world.page._message.words
    assert world.settings.load() == {}


def test_health_check_looks_again_after_a_download(world):
    checked = []
    world.monitor.checking.connect(checked.append)
    world.models.files_changed.emit()
    assert "voice_engine" in checked


@pytest.mark.parametrize(("typed", "why"), [("1081", "multiple of 2"), ("wide", "whole number")])
def test_a_wrong_size_is_explained_at_its_field_and_goes_back(world, typed, why):
    folders = world.part(FoldersSection)
    folders._width.set_text(typed)
    press(folders, "Use this size")
    words = folders._width.toolTip()
    assert (words[:9], why in words, typed in words) == ("The width", True, True)
    assert folders._height.toolTip() == ""
    assert folders._width.text() == "1920"
    assert world.settings.load() == {}
    folders._width.set_text("1280")
    press(folders, "Use this size")
    assert folders._width.toolTip() == ""
    assert folders._size.currentText() == "1280 × 1080"


def test_a_size_of_ones_own_can_be_chosen_again(world):
    folders = world.part(FoldersSection)
    world.settings.change("output", {"width": 1280, "height": 720})
    folders.refresh()
    folders._size.picked.emit("3840 × 2160")
    assert world.settings.value("output.width") == 3840
    folders._size.picked.emit("1280 × 720")
    assert (folders._width.text(), folders._height.text()) == ("1280", "720")


def test_the_frame_rate_is_saved_and_60_is_recommended(world):
    rate = world.part(FoldersSection)._rate
    assert (rate.currentData(), "recommended" in rate.currentText()) == (60, True)
    rate.picked.emit(30)
    assert world.settings.value("output.fps") == 30
    assert rate.currentData() == 30


def test_scrolling_over_a_list_changes_nothing(world):
    rate = world.part(FoldersSection)._rate
    turn = QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(rate, turn)
    assert rate.currentData() == 60


def test_a_default_corner_shows_the_upper_body(world):
    defaults = world.part(DefaultsSection)
    defaults._look._corner._boxes["top right"].click()
    performance = world.settings.effective().performance
    assert (performance.corner, performance.body) == ("top right", "torso")
    defaults._look._background.picked.emit("blue")
    assert defaults._look.shown_cards == {"character", "view", "background", "corner"}


def test_a_default_character_that_is_gone_is_shown_as_missing(world):
    world.settings.change("puppet", "bob")
    defaults = world.part(DefaultsSection)
    defaults.refresh()
    assert "bob is missing" in defaults._look._character.notice


def test_the_speech_models_are_listed_and_a_wrong_folder_is_refused(world, monkeypatch):
    section = world.part(SpeechSection)
    model = SpeechModel("small", world.folder / "small", 500_000_000, "English only")
    section._show(SpeechOverview([model], model, "", "Processor. It is the only one."))
    buttons = list(section._models._buttons.values())
    assert [each.text() for each in buttons] == ["Automatic, the best one on this PC", "small"]
    assert buttons[0].isChecked()
    section._show(SpeechOverview([model], model, "", "Processor. It is the only one."))
    assert list(section._models._buttons.values()) == buttons  # not built again
    answer_folder(monkeypatch, world.folder)
    press(section, "Browse to a folder…")
    assert "was not found" in world.page._message.words
    assert world.settings.load() == {}


def test_a_program_can_be_pointed_to_and_found_again(world, monkeypatch):
    section = world.part(ToolsSection)
    row = section._rows["rhubarb"]
    assert row._forget_button.isHidden()
    program = str(world.folder / "rhubarb.exe")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_, **__: (program, ""))
    press(row, "Browse…")
    assert world.settings.value("tools.rhubarb") == program
    assert row._chip.words == "Ready"
    press(row, "Find it for me")
    assert world.settings.value("tools.rhubarb") is None
    assert row._forget_button.isHidden()
    assert "speech" in [item.key for item in HEALTH_ITEMS]
    assert "speech" not in section._rows


def test_the_first_start_can_be_asked_for_unless_a_video_is_made(world):
    asked = []
    world.page.first_start_wanted.connect(lambda: asked.append(True))
    about = world.part(AboutSection)
    world.jobs.waiting = ["a job"]
    press(about, "Run the first start again")
    QApplication.processEvents()
    assert asked == []
    world.jobs.waiting = []
    press(about, "Run the first start again")
    QApplication.processEvents()
    assert asked == [True]


def test_makers_of_characters_are_thanked(world):
    about = world.part(AboutSection)
    world.characters.save_credits("ada", Credits(name="Ada", author="Mia"))
    about._show_thanks()
    press(about, "Copy")
    assert QApplication.clipboard().text().startswith('Character: "Ada" by Mia')
