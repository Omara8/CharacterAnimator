import os
import threading
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QRect, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from characteranimator.app.character_choice import CharacterChoice
from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.health import HEALTH_ITEMS, HealthReport
from characteranimator.app.job_events import (
    Job,
    JobFailed,
    JobFinished,
    JobRequest,
    JobStarted,
    StageProgress,
)
from characteranimator.app.layered_videos import LayeredVideos
from characteranimator.app.portraits import Portraits
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_summary import Progress, VideoSummary
from characteranimator.app.videos import VideoLibrary
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_use import VoiceUse
from characteranimator.config import OutputSettings
from characteranimator.core.finding import Finding
from characteranimator.doctor.status import Status
from characteranimator.window.background import Background
from characteranimator.window.card_grid import CardGrid
from characteranimator.window.characters_page import CharactersPage
from characteranimator.window.file_drop import FileDrop
from characteranimator.window.first_start import CHECK, FIX, GET, SETUP, FirstStartWindow
from characteranimator.window.first_start_get import GetStep
from characteranimator.window.first_start_setup import SetupStep
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.health_page import HealthPage
from characteranimator.window.icons import Drawing
from characteranimator.window.job_bar import JobBar, JobEvents
from characteranimator.window.main_window import MainWindow, Screen
from characteranimator.window.material import dialogs
from characteranimator.window.puppet_screen import PuppetScreen
from characteranimator.window.restore_dialog import RestoreDialog, when_words
from characteranimator.window.video_line import length_words
from characteranimator.window.videos_page import VideosPage
from dropping import drop_on
from reachable import assert_reachable

NO_STILLS = SimpleNamespace(of=lambda _video: None)


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def background():
    workers = Background()
    yield workers
    workers.close()


class FakeService:
    """Every item is ready, except those named in `missing`."""

    def __init__(self, *missing):
        self.missing = set(missing)

    def check(self, item):
        return HealthReport(item, Status.MISSING if item.key in self.missing else Status.READY)

    def use_place(self, item, _chosen):
        self.missing.discard(item.key)


class SetupStub(SetupStep):
    def __init__(self):
        QWidget.__init__(self)


class GetStub(GetStep):
    def __init__(self):
        QWidget.__init__(self)
        self.looked = 0

    def look(self):
        self.looked += 1


def wait_until(qt, condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "it never happened"
        qt.processEvents()


def check_everything(qt, monitor):
    monitor.check_all()
    wait_until(qt, lambda: not monitor.is_checking)


def test_background_work_comes_back_on_the_windows_thread(qt, background):
    threads = []
    background.run(threading.get_ident, lambda worker: threads.extend((worker, None)), print)
    wait_until(qt, lambda: threads)
    assert threads[0] != threading.get_ident()
    caught = []
    background.run(lambda: 1 / 0, print, lambda _: caught.append(threading.get_ident()))
    wait_until(qt, lambda: caught)
    assert caught == [threading.get_ident()]


def test_first_start_goes_straight_to_setup_when_all_is_ready(qt, background):
    monitor = HealthMonitor(FakeService("voice_engine"), background)
    get = GetStub()
    window = FirstStartWindow(monitor, get, SetupStub())
    window._show_downloads()
    assert (window._steps.currentIndex(), get.looked) == (GET, 1)
    get.done.emit()
    assert window._steps.currentIndex() == CHECK
    wait_until(qt, lambda: not monitor.is_checking)
    window._after_check()
    assert window._steps.currentIndex() == SETUP


def test_continue_turns_on_when_the_last_needed_item_is_found(qt, background):
    monitor = HealthMonitor(FakeService("rhubarb"), background)
    window = FirstStartWindow(monitor, GetStub(), SetupStub())
    check_everything(qt, monitor)
    window._after_check()
    fix = window._steps.currentWidget()
    assert window._steps.currentIndex() == FIX
    assert not fix._next.isEnabled()
    rhubarb = next(item for item in HEALTH_ITEMS if item.key == "rhubarb")
    monitor.use_place(rhubarb, Path("rhubarb.exe"))
    wait_until(qt, lambda: not monitor.is_checking)
    assert fix._next.isEnabled()


def main_window(monitor):
    health = Screen("Health Check", "", Drawing.PULSE, HealthPage(monitor))
    screens = [Screen("Videos", "", Drawing.VIDEO, QWidget()), health]
    return MainWindow(screens, health, monitor, JobBar(JobEvents(), print))


def test_the_warning_shows_only_while_something_needed_is_missing(qt, background):
    service = FakeService("speech")
    monitor = HealthMonitor(service, background)
    window = main_window(monitor)
    check_everything(qt, monitor)
    assert not window._warning_row.isHidden()
    assert "Speech model" in window._warning.words
    service.missing.clear()
    check_everything(qt, monitor)
    assert window._warning_row.isHidden()


def test_the_health_page_shows_results_from_before_it_opened(qt, background):
    monitor = HealthMonitor(FakeService("ffmpeg"), background)
    check_everything(qt, monitor)
    page = HealthPage(monitor)
    ffmpeg, graphics = page._cards["ffmpeg"], page._cards["graphics"]
    assert (ffmpeg.word, ffmpeg._buttons.isHidden()) == ("Missing", False)
    assert (graphics.word, graphics._buttons.isHidden()) == ("Ready", True)


def test_no_health_button_is_cut_off_in_any_window(qt, background):
    monitor = HealthMonitor(FakeService(*(item.key for item in HEALTH_ITEMS)), background)
    window = main_window(monitor)
    window.setMinimumSize(1, 1)
    window.show()
    check_everything(qt, monitor)
    window.open_screen(window._screens[1])
    assert_reachable(window, "Health Check")
    window.close()


def test_the_job_bar_follows_a_job():
    stopped = []
    events = JobEvents()
    bar = JobBar(events, stopped.append)
    assert bar.isHidden()
    job = Job(1, JobRequest("clip"))
    events.happened.emit(JobStarted(job))
    assert not bar.isHidden()
    assert bar._line.is_busy
    events.happened.emit(StageProgress(job, "film", 0.42))
    assert not bar._line.is_busy
    shown = [label.text() for label in (bar._title, bar._step, bar._percent)]
    assert shown == ["clip", "Filming", "42%"]
    bar._stop_button.click()
    assert stopped == [job]
    events.happened.emit(JobFailed(job, "no sound"))
    assert (bar._result.words, bar._step.text()) == ("Failed", "no sound")
    assert bar._stop_button.isHidden()
    events.happened.emit(JobStarted(job))
    events.happened.emit(JobFinished(job, None))
    assert bar._result.words == "Done"
    bar._close_button.click()
    assert bar.isHidden()


def test_the_menu_gets_narrow_with_the_window(qt, background):
    window = main_window(HealthMonitor(FakeService(), background))
    window.setMinimumSize(1, 1)
    window.show()
    window.resize(1280, 800)
    qt.processEvents()
    wide = window._side.width()
    window.resize(900, 600)
    qt.processEvents()
    assert window._side.width() < wide
    window.close()


def test_only_finished_videos_can_be_played(background, tmp_path):
    page = VideosPage(None, None, SimpleNamespace(), background, NO_STILLS)
    done = VideoSummary("a", tmp_path, Progress.READY, "", 61.4, tmp_path / "video.mp4")
    waiting = VideoSummary("b", tmp_path, Progress.WAITING, "", None, None)
    page.show_videos([done, waiting])
    lines = page._list.lines
    assert [lines[name]._play.isHidden() for name in ("a", "b")] == [False, True]
    page.show_videos([])
    assert page._views.currentWidget() is page._nothing
    assert page._new.isHidden()


def test_the_list_of_videos_is_changed_in_place_and_can_be_searched(background, tmp_path):
    def video(name, progress=Progress.WAITING):
        return VideoSummary(name, tmp_path, progress, "", None, None)

    page = VideosPage(None, None, SimpleNamespace(), background, NO_STILLS)
    names = [f"clip {letter}" for letter in "abcdefghi"]
    page.show_videos([video(name) for name in names])
    before = dict(page._list.lines)
    page.show_videos([video(name, Progress.READY) for name in names])
    assert page._list.lines == before
    assert before["clip a"]._status.words == "Ready"

    assert not page._search.isHidden()
    page._search.set_text("CLIP B")
    assert [name for name in names if not before[name].isHidden()] == ["clip b"]
    page.show_videos([video(name) for name in names[1:]])
    assert page._search.isHidden()
    assert not any(line.isHidden() for line in page._list.lines.values())


def test_pressing_a_video_opens_it(background, tmp_path):
    page, opened = VideosPage(None, None, SimpleNamespace(), background, NO_STILLS), []
    page.opened.connect(opened.append)
    page.show_videos([VideoSummary("a", tmp_path, Progress.WAITING, "", None, None)])
    page._list.lines["a"].pressed.emit()
    assert opened == ["a"]


def more_menu(page, name):
    return {action.text(): action for action in page._list.lines[name]._menu.actions()}


def test_a_video_can_be_renamed_copied_deleted_and_put_back(qt, background, tmp_path, monkeypatch):
    videos = VideoLibrary(tmp_path, lambda _: [])
    videos.create("clip")
    busy = set()
    jobs = SimpleNamespace(is_busy_with=busy.__contains__)
    page = VideosPage(videos, LayeredVideos(videos, lambda _: []), jobs, background, NO_STILLS)

    def shown(*names):
        page.refresh()
        wait_until(qt, lambda: sorted(page._list.lines) == sorted(names))
        assert videos_named() == list(names)

    def videos_named():
        return [video.name for video in videos.all()]

    shown("clip")
    more_menu(page, "clip")["Make a copy"].trigger()
    wait_until(qt, lambda: len(videos_named()) == 2)
    monkeypatch.setattr(dialogs, "ask_text", lambda *_: "first")
    more_menu(page, "clip")["Rename…"].trigger()
    assert videos_named() == ["clip 2", "first"]
    monkeypatch.setattr(dialogs, "ask", lambda *_, **__: True)
    shown("clip 2", "first")
    more_menu(page, "clip 2")["Delete…"].trigger()
    assert videos_named() == ["first"]
    assert page._snackbar.words == "clip 2 was deleted"
    page._snackbar._button.click()
    assert videos_named() == ["clip 2", "first"]
    shown("clip 2", "first")
    more_menu(page, "clip 2")["Delete…"].trigger()

    warnings = []
    monkeypatch.setattr(dialogs, "tell", lambda *words: warnings.append(words[-1]))
    busy.add("first")
    page._change(lambda: page._give_name("first", "other"))
    assert "is being made" in warnings[0]

    dialog = RestoreDialog("Deleted videos", videos.deleted, videos.restore, page)
    button_named(dialog, "Restore").click()
    assert dialog._message.words == "clip 2 is back"
    assert videos_named() == ["clip 2", "first"]
    assert videos.deleted() == []


def button_named(parent, words):
    return next(each for each in parent.findChildren(QPushButton) if each.text() == words)


def test_when_words():
    now = datetime.now()
    assert when_words(now) == f"Deleted today, {now:%H:%M}"
    assert when_words(datetime(2024, 3, 5)) == "Deleted 5 Mar 2024"


def test_length_words():
    assert [length_words(seconds) for seconds in (None, 61.4, 3725)] == ["–", "1:01", "62:05"]


@pytest.mark.parametrize(("name", "taken"), [("hero.GLB", True), ("hero.fbx", False)])
def test_the_drop_area_takes_only_its_own_kind_of_file(tmp_path, name, taken):
    browse, received, pressed = QPushButton(), [], []
    browse.clicked.connect(lambda: pressed.append(True))
    drop = FileDrop((".glb",), "", "", browse)
    drop.dropped.connect(received.append)
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(tmp_path / name))])
    copy, left, no_keys = (
        Qt.DropAction.CopyAction,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    drop.dropEvent(QDropEvent(QPoint(1, 1), copy, data, left, no_keys))
    assert received == ([tmp_path / name] if taken else [])
    QTest.mouseClick(drop, left, pos=QPoint(3, 3))
    assert pressed == [True]


@pytest.fixture
def characters(background, tmp_path):
    """The screen with one character, `ada`; `findings` is what the next check says."""
    file = tmp_path / "ada.glb"
    file.write_bytes(b"glTF")
    findings = []
    library = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _: findings})
    library.add_model(file)
    videos = VideoLibrary(tmp_path / "videos", lambda _: [])
    settings = SettingsStore(tmp_path / "config.yaml")
    choice = CharacterChoice(library, settings, videos, None)
    voices = VoiceLibrary(tmp_path)
    use = VoiceUse(voices, library, videos, settings, None)

    def draw(_source):
        return Image.new("RGBA", (8, 8))

    puppets = PuppetScreen(library, OutputSettings, background)
    page = CharactersPage(library, choice, voices, use, Portraits(draw), draw, background, puppets)
    return SimpleNamespace(
        page=page,
        library=library,
        choice=choice,
        findings=findings,
        file=file,
        voices=voices,
        videos=videos,
    )


def check_file(qt, characters):
    page = characters.page
    page.check_file(characters.file)
    wait_until(qt, lambda: page._views.currentWidget() is page._check)
    return page._check


def test_a_new_character_joins_the_others_and_changes_no_video(qt, characters):
    check = check_file(qt, characters)
    assert check._title.text() == "This character can do everything"
    check._name.set_text("Grace")
    check._add.click()
    wait_until(qt, lambda: len(characters.library.all()) == 2)
    assert [character.name for character in characters.library.all()] == ["ada", "Grace"]
    assert characters.choice.current is None


def test_a_weak_character_can_be_added_but_a_broken_one_cannot(qt, characters):
    characters.findings.append(Finding("warning", "No finger bones"))
    assert check_file(qt, characters)._add.isEnabled()
    characters.page._show_list()
    characters.findings.append(Finding("error", "No skeleton"))
    check = check_file(qt, characters)
    assert check._title.text() == "This file cannot be used"
    check._name.set_text("Another name")
    assert not check._add.isEnabled()


def test_a_card_says_how_many_videos_a_character_is_in(qt, characters):
    page = characters.page
    page.refresh()
    card = page._list.card("ada")
    assert card._about.words == "3D · not used yet"
    characters.videos.create("one")
    characters.videos.create("two", "ada")
    page.refresh()
    assert card._about.words == "3D · used in 1 video"
    characters.choice.use("ada")
    page.refresh()
    assert page._list.card("ada") is card  # it is changed in place
    assert card._about.words == "3D · used in 2 videos"
    assert [line.text() for line in card._menu().actions()] == ["Rename", "Remove"]
    wait_until(qt, lambda: card.portrait.has_picture)


def test_the_default_voice_is_chosen_on_the_card(characters):
    sound = characters.file.with_name("deep.wav")
    sound.write_bytes(b"sound")
    voice = characters.voices.add(sound, "Storyteller")
    page = characters.page
    page.refresh()
    card = page._list.card("ada")
    assert card.voice.words == "Not chosen yet"
    card.voice._pick(voice.id)
    assert characters.library.get("ada").credits.voice == voice.id
    assert card.voice.words == "Storyteller"
    card.voice.picked.emit(None)
    assert characters.library.get("ada").credits.voice is None
    assert card.voice.words == "Not chosen yet"


def test_characters_are_found_by_their_name(characters):
    characters.library.add_model(characters.file, "Grace")
    page = characters.page
    page.refresh()
    people = page._list
    people._search.set_text("gra")
    assert people.card("ada").isHidden() and not people.card("Grace").isHidden()
    people._search.set_text("nobody")
    assert not people._none_found.isHidden()
    people._search.set_text("")
    assert not people.card("ada").isHidden() and people._none_found.isHidden()


def test_a_removed_character_can_be_put_back_at_once(characters, monkeypatch):
    page = characters.page
    characters.choice.use("ada")
    page.refresh()
    monkeypatch.setattr(dialogs, "ask", lambda *_, **__: True)
    page._list.card("ada").remove.emit()
    assert characters.library.all() == []
    assert not page._list._invitation.isHidden()
    page._snackbar._act()
    assert [each.id for each in characters.library.all()] == ["ada"]
    assert characters.choice.current == "ada"


def test_a_model_can_be_dropped_anywhere_on_the_characters(qt, characters):
    page = characters.page
    drop_on(page._list, characters.file)
    wait_until(qt, lambda: page._views.currentWidget() is page._check)


def test_a_cancelled_check_does_not_come_back(qt, characters):
    page = characters.page
    page.check_file(characters.file)
    page._working.cancelled.emit()
    done = []
    page._background.run(lambda: None, done.append, done.append)
    wait_until(qt, lambda: done)
    assert page._views.currentWidget() is page._list


@pytest.mark.parametrize(("width", "across"), [(219, 1), (456, 2), (700, 3)])
def test_the_cards_use_the_width_there_is(width, across):
    grid, cards = CardGrid(220, 16), [QWidget() for _ in range(5)]
    holder = QWidget()
    holder.setLayout(grid)
    grid.set_cards(cards)
    grid.setGeometry(QRect(0, 0, width, 500))
    assert sum(card.y() == 0 for card in cards) == across
    assert max(card.geometry().right() for card in cards) == width - 1


def test_a_puppet_can_be_started_and_left_again(characters):
    page = characters.page
    page.make_puppet()
    assert page._views.currentWidget() is page._puppets
    page._puppets.closed.emit()
    assert page._views.currentWidget() is page._list
