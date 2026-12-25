"""The Live screen as a remote control. A stand-in answers it, so nothing is started or heard."""

import time
from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QBuffer, QByteArray, Qt
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QPushButton

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.character_kind import CharacterKind
from characteranimator.performance.moves import MOVES as ALL_MOVES
from characteranimator.performance.moves import move_named
from characteranimator.programs.program import FILE_NAME, program_folder
from characteranimator.service.client import Listening, Pixels, Watching
from characteranimator.window import live_camera, microphone_list
from characteranimator.window.background import Background
from characteranimator.window.live_camera import START_FIRST, LiveCamera
from characteranimator.window.live_help import ADDRESS, OutsideHelp, wave_by_address
from characteranimator.window.live_page import LivePage
from characteranimator.window.live_preview import LivePreview
from characteranimator.window.live_remote import LOOK_AGAIN_MS, LiveRemote
from characteranimator.window.live_wishes import MOVES
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.fields import SearchField
from characteranimator.window.material.switch import Switch
from characteranimator.window.microphone_list import WINDOWS_CHOICE
from characteranimator.window.models_work import ModelWork
from characteranimator.window.phone_guide import PhonesFound
from fake_downloads import FakeDownloads
from fake_live import FRESH, FakeLive
from people import Animation, Person, write_person


class FakeTogether:
    """Stands in for the entry that Windows starts, which is never written here."""

    on = False
    refusal = None

    def is_on(self) -> bool:
        return self.on

    def turn_on(self) -> None:
        if self.refusal:
            raise self.refusal
        self.on = True

    def turn_off(self) -> None:
        self.on = False


class Device:
    """A microphone or a webcam."""

    def __init__(self, name: str):
        self._name = name

    def description(self) -> str:
        return self._name


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def microphones(monkeypatch):
    """Two made-up ones."""
    connected = [Device("Headset"), Device("Desk")]

    class Devices(QMediaDevices):
        @staticmethod
        def audioInputs():
            return connected

    monkeypatch.setattr(microphone_list, "QMediaDevices", Devices)
    return connected


@pytest.fixture(autouse=True)
def webcams(monkeypatch):
    """Two made-up ones."""
    connected = [Device("Laptop"), Device("Tripod")]

    class Devices(QMediaDevices):
        @staticmethod
        def videoInputs():
            return connected

    monkeypatch.setattr(live_camera, "QMediaDevices", Devices)
    return connected


@pytest.fixture
def library(tmp_path):
    return CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _file: []})


@pytest.fixture
def live():
    return FakeLive()


@pytest.fixture
def together():
    return FakeTogether()


@pytest.fixture
def open_page(tmp_path, library, live, together):
    opened = []

    def open_one() -> LivePage:
        work = Background()
        settings = SettingsStore(tmp_path / "config.yaml")
        downloads = ModelWork(FakeDownloads(is_complete=True), work)
        camera = LiveCamera(
            settings, work, downloads, live.camera_picture, lambda: PhonesFound(has_adb=True)
        )
        remote = LiveRemote(live, work)
        preview = LivePreview(work, live.preview)
        page = LivePage(settings, library, remote, work, downloads, together, camera, preview)
        opened.append((page, work))
        page.resize(1000, 640)
        page.show()
        wait_for(lambda: word(page) != "Checking")
        return page

    yield open_one
    for page, work in opened:
        page.close()
        work.close()


@pytest.fixture
def page(tmp_path, library, open_page):
    for name in ("ada", "bob"):
        library.add_model(write_person(tmp_path / f"{name}.glb", Person()))
    return open_page()


@pytest.fixture
def running(page, live):
    live.now = replace(FRESH, character="ada")
    wait_for(lambda: word(page) == "Live")
    return page


def wait_for(happened, seconds: float = 10) -> None:
    end = time.monotonic() + seconds
    while not happened():
        assert time.monotonic() < end, "it never happened"
        QTest.qWait(5)
        time.sleep(0.005)  # lets the background work


def small_jpeg() -> bytes:
    """Dark at the left, bright at the right."""
    image = QImage(16, 16, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.black)
    for across in range(8, 16):
        for down in range(16):
            image.setPixelColor(across, down, Qt.GlobalColor.white)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPG", 95)
    return data.data()


def word(page) -> str:
    return page._top._chip.words


def press(widget, words: str) -> None:
    next(b for b in widget.findChildren(QPushButton) if b.text() == words).click()


def choose(offered, name: str) -> None:
    offered.setCurrentIndex(offered.findText(name))
    offered.activated.emit(offered.currentIndex())


def test_it_starts_as_chosen_and_stops(page, live):
    assert word(page) == "Not running"
    choose(page._looks._who, "bob")
    press(page._looks, "Green screen")
    assert not live.asked  # nothing runs yet
    press(page._top, "Start")
    assert word(page) == "Starting"
    wait_for(lambda: word(page) == "Live")
    assert live.asked == [("start", "bob"), ("ground", "green")]
    press(page._top, "Stop")
    wait_for(lambda: word(page) == "Not running")
    assert live.now is None


def test_a_slow_start_does_not_hold_up_the_window(page, live, monkeypatch):
    monkeypatch.setattr(live, "start", lambda _who: time.sleep(0.5))
    started = time.monotonic()
    press(page._top, "Start")
    assert time.monotonic() - started < 0.2


def test_a_start_that_fails_says_what_to_do(page, live):
    live.refusal = AppError("It did not start", "Try again")
    press(page._top, "Start")
    wait_for(lambda: word(page) == "Problem")
    assert page._top._problem.words == "It did not start. Try again."
    assert not page._top._start.isHidden() and page._looks.isEnabled()


def test_leaving_or_closing_never_stops_it_and_coming_back_shows_the_truth(
    running, live, open_page
):
    running.hide()
    live.now = replace(live.now, character="bob", mood="tender")
    running.show()
    wait_for(lambda: running._looks.character == "bob")
    running.close()
    assert word(open_page()) == "Live"
    assert live.now and not live.asked


def test_it_only_looks_while_it_can_be_seen(running, live, monkeypatch):
    running.hide()
    wait_for(lambda: not running._remote._is_busy)
    looked = []
    monkeypatch.setattr(live, "state", lambda: looked.append(True))
    end = time.monotonic() + 1.5 * LOOK_AGAIN_MS / 1000
    wait_for(lambda: time.monotonic() > end)
    assert not looked


def test_what_others_change_is_shown(running, live):
    live.now = replace(live.now, ground="green", mood="tender", listening=Listening("microphone"))
    wait_for(lambda: running._looks.ground == "green")
    assert running._wishes._mood.text() == "Mood: tender"
    assert not any(one.isChecked() for one in running._wishes._moods._segments.values())
    assert running._voice._microphones.currentText() == WINDOWS_CHOICE
    assert running._voice._listen.text() == "Stop listening"
    live.now = replace(live.now, shown=False)
    wait_for(lambda: word(running) == "Hidden")
    assert not running._wishes.isEnabled()
    press(running._top, "Show")
    wait_for(lambda: word(running) == "Live")


def test_while_it_comes_up_it_can_already_be_stopped(running, live):
    live.now = replace(live.now, character=None)
    wait_for(lambda: word(running) == "Starting")
    assert not running._top._stop.isHidden()
    assert running._looks.character == "ada"


def test_a_problem_of_the_service_is_shown_until_it_is_over(running, live):
    live.now = replace(live.now, problem="Desk was unplugged. Connect it.")
    wait_for(running._top._problem.isVisible)
    assert word(running) == "Live"
    live.now = replace(live.now, problem="")
    wait_for(running._top._problem.isHidden)


def test_a_refused_wish_is_explained_until_the_next_one(running, live):
    live.refusal = AppError("Bob is broken", "Check the model")
    choose(running._looks._who, "bob")
    wait_for(lambda: running._top._problem.words == "Bob is broken. Check the model.")
    assert running._looks.character == "ada"
    press(running._wishes, "Happy")
    wait_for(running._top._problem.isHidden)


def test_buttons_keys_and_pictures_play_moves(running, live):
    press(running._wishes, "2  Shrug")
    running.activateWindow()
    assert QTest.qWaitForWindowActive(running)
    QTest.keyClick(running, Qt.Key.Key_1)
    running._moves._shelf.shown[0].click()
    press(running._wishes, "Angry")
    wait_for(lambda: len(live.asked) == 4)
    assert live.asked == [
        ("play", "shrug"),
        ("play", "wave"),
        ("play", ALL_MOVES[0].name),
        ("mood", "angry"),
    ]
    assert all(move_named(move) for move in MOVES.values())


def test_every_move_can_be_searched(running):
    assert len(running._moves._shelf.shown) == len(ALL_MOVES)
    running._moves._find("half a shrug")
    assert [card.tag.name for card in running._moves._shelf.shown] == ["half a shrug"]
    running._moves._find("no such thing")
    assert running._moves._pages.currentWidget() is running._moves._none


def test_the_animations_of_the_character_on_stage_are_offered(running, live, library, tmp_path):
    nod = Animation((0.0, 1.0), {"Head": np.array([[0, 0, 0, 1.0], [0.6, 0, 0, 0.8]])})
    carol = library.add_model(write_person(tmp_path / "carol.glb", Person(), {"Big_Nod": nod})).id
    live.now = replace(live.now, character=carol)
    own = running._moves._shelf._more[1]
    wait_for(lambda: own.shown)
    own.shown[0].click()
    wait_for(lambda: live.asked == [("play", "big nod")])
    live.now = replace(live.now, character="ada")
    wait_for(lambda: not own.shown)


def test_a_number_in_the_search_plays_nothing(running, live):
    running.activateWindow()
    assert QTest.qWaitForWindowActive(running)
    field = running._moves.findChild(SearchField).line
    field.setFocus()
    QTest.keyClick(field, Qt.Key.Key_1)
    assert field.text() == "1" and not live.asked


def test_nothing_can_be_played_while_it_does_not_run(page):
    for part in (page._wishes, page._moves, page._voice._listen):
        assert not part.isEnabled()


def test_without_a_3d_character_it_says_what_to_do(open_page):
    page = open_page()
    assert "Add a 3D character" in page._top._words.text()
    assert not page._top._start.isEnabled()
    assert page._nobody.isVisible() and not page._who.isVisible()


def test_a_character_can_be_added_right_there_and_go_live(open_page, live, tmp_path):
    page = open_page()
    page._add.add(write_person(tmp_path / "ada.glb", Person()))
    wait_for(lambda: page._looks.character == "ada")
    assert page._settings.value("puppet") == "ada"
    assert page._who.isVisible() and not page._nobody.isVisible()
    press(page._top, "Start")
    wait_for(lambda: word(page) == "Live")
    assert live.asked[0] == ("start", "ada")


def test_the_character_can_be_seen_without_another_program(running, live):
    preview = running._preview
    assert preview.isVisible() and preview._small.image is None
    running.resize(900, 580)  # the page in the smallest window
    QTest.qWait(20)
    assert preview._small.size().toTuple() == (304, 171)
    assert preview.rect().contains(preview._small.geometry())
    assert running.height() == 580
    live.character_picture = Pixels(16, 9, bytes(16 * 9 * 4))
    wait_for(lambda: preview._small.image is not None)
    preview._small.click()
    assert preview._large.isVisible()
    live.now = replace(live.now, shown=False)
    wait_for(lambda: preview._small.image is None)
    running.hide()
    assert not preview._large.isVisible() and not preview._timer.isActive()


def test_nobody_sees_the_character_in_a_minimized_window(running, live):
    preview = running._preview
    live.character_picture = Pixels(16, 9, bytes(16 * 9 * 4))
    wait_for(lambda: preview._small.image is not None)
    asked = []
    preview._take_picture = lambda: asked.append(1)
    running.showMinimized()
    QTest.qWait(200)
    assert len(asked) <= 1  # one may have been on its way
    preview._large.show()
    wait_for(lambda: len(asked) > 2)
    preview._large.hide()


def test_setting_up_makes_room_for_steering(page, live):
    assert page._stream.isVisible() and not page._steering.isVisible()
    assert not page._preview.isVisible()
    live.now = replace(FRESH, character="ada")
    wait_for(page._steering.isVisible)
    assert page._moves.isVisible() and not page._stream.isVisible()


def test_it_can_come_on_together_with_streamlabs(page, together):
    switch = page._stream.findChild(Switch)
    assert not switch.isChecked()
    switch.click()
    assert together.on and switch.isChecked()
    switch.click()
    assert not together.on
    together.refusal = AppError("Windows did not allow this", "Try again")
    switch.click()
    assert not switch.isChecked()


def test_a_recording_is_chosen_remembered_and_played(running, live, monkeypatch, tmp_path):
    file = str(tmp_path / "voice.wav")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (file, ""))
    press(running._voice, "A recording")
    press(running._voice, "Listen")  # there is none yet, so it asks for one
    assert running._settings.value("live_recording") == file
    assert running._voice._note.text() == "voice.wav"
    press(running._voice, "Listen")
    wait_for(lambda: running._voice._is_on)
    press(running._voice, "Stop listening")
    wait_for(lambda: not running._voice._is_on)
    assert live.asked == [
        ("listening", Listening("recording", file)),
        ("listening", Listening("nothing")),
    ]


def test_every_microphone_can_be_chosen_and_is_remembered(running, live):
    press(running._voice, "Microphone")
    offered = running._voice._microphones
    assert offered.isVisible()
    names = [offered.itemText(place) for place in range(offered.count())]
    assert names == [WINDOWS_CHOICE, "Headset", "Desk"]
    choose(offered, "Desk")
    assert running._settings.value("live_microphone") == "Desk"
    assert not live.asked  # choosing opens nothing
    press(running._voice, "Listen")
    wait_for(lambda: running._voice._is_on)
    choose(offered, WINDOWS_CHOICE)  # used at once while listening
    wait_for(lambda: len(live.asked) == 2)
    assert live.asked == [
        ("listening", Listening("microphone", "Desk")),
        ("listening", Listening("microphone", None)),
    ]
    assert running._settings.value("live_microphone") is None


def test_another_source_stops_the_listening(running, live):
    press(running._voice, "Microphone")
    press(running._voice, "Listen")
    wait_for(lambda: running._voice._is_on)
    press(running._voice, "A recording")
    wait_for(lambda: live.now.listening.to == "nothing")
    assert running._voice._browse.isVisible()


def test_an_unplugged_microphone_stays_in_the_list(running, microphones):
    choose(running._voice._microphones, "Desk")
    microphones.pop()
    running._voice._microphones._list()
    assert running._voice._microphones.currentText() == "Desk (not connected)"


def test_a_webcam_is_chosen_remembered_and_watched(running, live):
    camera = running._camera
    assert not camera._webcams.isVisible() and not camera._try.isVisible()
    press(camera, "Webcam")
    wait_for(camera._picture.isVisible)
    choose(camera._webcams, "Tripod")
    wait_for(lambda: len(live.asked) == 2)
    assert live.asked == [
        ("watching", Watching("webcam", None)),
        ("watching", Watching("webcam", "Tripod")),
    ]
    assert running._settings.value("live_camera") == "webcam"
    assert running._settings.value("live_webcam") == "Tripod"
    press(camera, "Off")
    wait_for(lambda: live.now.watching.to == "nothing")
    assert not camera._try.isVisible() and running._settings.value("live_camera") == "nothing"


def test_a_camera_chosen_before_the_start_is_only_remembered(page, live):
    press(page._camera, "Webcam")
    assert page._settings.value("live_camera") == "webcam" and not live.asked
    assert page._camera._words.text() == START_FIRST
    assert not page._camera._picture.isVisible()


def test_the_picture_and_the_face_are_shown_only_while_they_can_be_seen(running, live):
    camera = running._camera
    live.picture = small_jpeg()
    live.now = replace(live.now, watching=Watching("webcam", "Laptop"))
    wait_for(lambda: camera._picture.has_image)
    assert camera._sees.words == "I do not see a face" and not camera._straight.isEnabled()
    live.now = replace(live.now, sees_face=True)
    wait_for(camera._straight.isEnabled)
    assert camera._sees.words == "I see your face"
    press(camera, "I look straight ahead now")
    wait_for(lambda: live.asked == [("look_straight",)])
    running.hide()
    assert not camera._timer.isActive()


def test_the_picture_is_a_mirror_image_when_the_character_is_one():
    image = live_camera._as_image(small_jpeg, is_mirrored=False)
    mirrored = live_camera._as_image(small_jpeg, is_mirrored=True)
    assert image.pixelColor(4, 8).lightness() < 60 < 200 < mirrored.pixelColor(4, 8).lightness()
    assert live_camera._as_image(lambda: b"no picture", is_mirrored=True) is None


@pytest.mark.parametrize(("size", "column", "row"), [((32, 16), 72, 10), ((16, 32), 10, 72)])
def test_the_picture_keeps_its_own_shape(size, column, row):
    picture = live_camera.FacePicture()
    image = QImage(*size, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.red)
    picture.show_image(image)
    shown = picture.grab().toImage()
    middle = shown.width() // 2
    scale = shown.width() / live_camera.PICTURE_SIZE
    assert shown.pixelColor(middle, middle) == Qt.GlobalColor.red
    assert shown.pixelColor(round(column * scale), round(row * scale)) != Qt.GlobalColor.red


def test_the_camera_is_moved_while_live_and_saved_when_let_go(running, live):
    slider = running._view._sliders["camera_angle"]
    slider.setSliderDown(True)
    slider.setSliderPosition(20)
    wait_for(lambda: live.asked == [("change_view", {"camera_angle": 20})])
    assert running._settings.value("live_view.camera_angle") == 0
    slider.setSliderPosition(42)
    slider.setSliderDown(False)
    wait_for(lambda: live.now.view["camera_angle"] == 42)
    assert running._settings.value("live_view.camera_angle") == 42


def test_before_the_start_the_camera_is_only_remembered(page, live):
    page._view._looks.picked.emit("screen")
    assert page._settings.value("live_view.looks_at") == "screen"
    assert page._settings.value("live_view.camera_angle") == 35
    assert not live.asked


def test_the_angle_of_the_real_camera_is_taken_over_and_saved(running, live):
    camera = running._camera
    live.now = replace(live.now, watching=Watching("webcam", "Laptop"), sees_face=True)
    wait_for(camera._match.isEnabled)
    press(camera, "Use my camera's angle")
    wait_for(lambda: running._view._sliders["camera_angle"].value() == -40)
    assert running._settings.value("live_view.camera_angle") == -40


def test_mirror_and_strength_are_saved_and_sent(running, live):
    camera = running._camera
    camera._mirror.click()
    camera._strength.setValue(30)
    wait_for(lambda: len(live.asked) == 2)
    assert live.asked == [("follow_face", False, 1.0), ("follow_face", False, 1.5)]
    assert running._settings.value("live_mirror") is False
    assert running._settings.value("live_face_strength") == 1.5
    assert camera._strength_words.text() == "150 %"


def test_a_camera_that_others_switched_off_can_be_turned_on_again(running, live):
    camera = running._camera
    live.now = replace(live.now, watching=Watching("webcam", "Tripod"))
    wait_for(lambda: camera._webcams.currentText() == "Tripod")
    live.now = replace(live.now, watching=Watching())
    wait_for(camera._turn_on.isVisible)
    press(camera, "Turn the camera on")
    wait_for(lambda: live.asked == [("watching", Watching("webcam", "Tripod"))])


def test_without_a_webcam_it_says_so_and_waits_for_one(running, live, webcams):
    plugged = webcams.pop()
    webcams.clear()
    camera = running._camera
    press(camera, "Webcam")
    assert camera._no_webcam.isVisible() and not camera._try.isVisible()
    webcams.append(plugged)
    camera._webcams._list_again()
    wait_for(lambda: live.now.watching == Watching("webcam", None))
    assert camera._webcams.isVisible() and not camera._no_webcam.isVisible()


def test_the_lines_for_other_programs_can_be_copied():
    page = OutsideHelp()
    copies = {one.toolTip(): one for one in page.findChildren(IconButton)}
    copies["Copy: Address"].click()
    assert QGuiApplication.clipboard().text() == ADDRESS
    copies["Copy: Start it"].click()
    assert QGuiApplication.clipboard().text() == f'"{program_folder() / FILE_NAME}" live'


def test_the_example_can_be_typed_on_each_system():
    windows = f'curl.exe {ADDRESS}/move -d "{{\\"name\\": \\"wave\\"}}"'
    assert wave_by_address("win32") == windows
    assert wave_by_address("linux") == f"""curl {ADDRESS}/move -d '{{"name": "wave"}}'"""
