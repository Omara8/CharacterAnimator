"""The Live screen as a remote control. A stand-in answers it, so nothing is started or heard."""

import time
from dataclasses import replace

import pytest
from PIL import Image

pytest.importorskip("PySide6")

from PySide6.QtCore import QBuffer, QByteArray, Qt
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QPushButton

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.portraits import PORTRAIT_FILE, Portraits
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.character_kind import CharacterKind
from characteranimator.programs.program import FILE_NAME, program_folder
from characteranimator.service.client import VOICE_PAGE, Listening, Pixels, Watching
from characteranimator.sound.effects import NORMAL
from characteranimator.window import live_camera, microphone_list
from characteranimator.window.background import Background
from characteranimator.window.live_camera import CHOSEN, MINE, START_FIRST, LiveCamera
from characteranimator.window.live_help import ADDRESS, OutsideHelp, VoiceFile, wave_by_address
from characteranimator.window.live_page import STREAM_TAB, LivePage
from characteranimator.window.live_preview import NOT_LIVE, SIZE, LivePreview
from characteranimator.window.live_remote import LOOK_AGAIN_MS, LiveRemote
from characteranimator.window.live_sound import LOOK_EVERY_MS, LevelMeter, Sound, sound_of
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.switch import Switch
from characteranimator.window.microphone_list import WINDOWS_CHOICE
from characteranimator.window.models_work import ModelWork
from characteranimator.window.phone_guide import PhonesFound
from fake_downloads import FakeDownloads
from fake_live import FRESH, FakeLive
from people import Person, write_person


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
        page = LivePage(
            settings,
            library,
            Portraits(lambda _folder: Image.new("RGBA", (8, 8))),
            PresetLibrary(settings),
            remote,
            work,
            together,
            camera,
            preview,
        )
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


def chosen(page) -> str:
    """The name of the character whose card is chosen."""
    cards = page._picker._cards._cards.values()
    return next(card._title.text() for card in cards if card.is_chosen)


def test_it_starts_as_chosen_and_stops(page, live):
    assert word(page) == "Not running" and chosen(page) == "ada"
    page._picker.picked.emit("bob")
    choose(page._looks._grounds, "Green screen")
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
    assert not page._top._start.isHidden()
    assert page._looks.isEnabled() and page._picker.isEnabled()


def test_live_has_a_character_of_its_own(page, live, open_page):
    page._picker.picked.emit("bob")
    assert page._settings.value("live_character") == "bob" and not live.asked
    assert page._settings.value("puppet") is None
    page.close()
    assert chosen(open_page()) == "bob"


def test_leaving_or_closing_never_stops_it_and_coming_back_shows_the_truth(
    running, live, open_page
):
    running.hide()
    live.now = replace(live.now, character="bob", mood="tender")
    running.show()
    wait_for(lambda: chosen(running) == "bob")
    running.close()
    assert word(open_page()) == "Live"
    assert live.now and not live.asked


def test_it_only_looks_while_it_can_be_seen(running, live, monkeypatch):
    running.hide()
    wait_for(lambda: not (running._remote._is_busy or running._voice._meter._is_looking))
    looked = []
    monkeypatch.setattr(live, "state", lambda: looked.append(True))
    end = time.monotonic() + 1.5 * LOOK_AGAIN_MS / 1000
    wait_for(lambda: time.monotonic() > end)
    assert not looked


def test_what_others_change_is_shown(running, live):
    live.now = replace(live.now, ground="green", preset="robot", listening=Listening("microphone"))
    wait_for(lambda: running._looks.ground == "green")
    assert running._voice._microphones.currentText() == WINDOWS_CHOICE
    assert running._voice._presets.currentText() == "Robot"
    assert running._settings.value("live_preset") is None
    live.now = replace(live.now, shown=False)
    wait_for(lambda: word(running) == "Hidden")
    assert not running._voice._mute.isEnabled()
    press(running._top, "Show")
    wait_for(lambda: word(running) == "Live")


def test_while_it_comes_up_it_can_already_be_stopped(running, live):
    live.now = replace(live.now, character=None)
    wait_for(lambda: word(running) == "Starting")
    assert not running._top._stop.isHidden()
    assert chosen(running) == "ada"


def test_a_problem_of_the_service_is_shown_until_it_is_over(running, live):
    live.now = replace(live.now, problem="Desk was unplugged. Connect it.")
    wait_for(running._top._problem.isVisible)
    assert word(running) == "Live"
    live.now = replace(live.now, problem="")
    wait_for(running._top._problem.isHidden)


def test_a_refused_wish_is_explained_until_the_next_one(running, live):
    live.refusal = AppError("Bob is broken", "Check the model")
    running._picker.picked.emit("bob")
    wait_for(lambda: running._top._problem.words == "Bob is broken. Check the model.")
    assert chosen(running) == "ada"
    choose(running._looks._grounds, "Blue screen")
    wait_for(running._top._problem.isHidden)


def test_without_a_3d_character_it_says_what_to_do(open_page):
    page = open_page()
    assert "Add a 3D character" in page._top._words.text()
    assert not page._top._start.isEnabled()
    assert page._nobody.isVisible() and not page._who.isVisible()


def test_a_character_can_be_added_right_there_and_go_live(open_page, live, tmp_path):
    page = open_page()
    page._add.add(write_person(tmp_path / "ada.glb", Person()))
    wait_for(page._who.isVisible)
    assert chosen(page) == "ada" and page._settings.value("live_character") == "ada"
    assert page._settings.value("puppet") == "ada"
    wait_for((tmp_path / "puppets" / "ada" / PORTRAIT_FILE).is_file)
    assert page._who.isVisible() and not page._nobody.isVisible()
    press(page._top, "Start")
    wait_for(lambda: word(page) == "Live")
    assert live.asked[0] == ("start", "ada")


def test_the_character_can_be_seen_without_another_program(running, live):
    preview = running._preview
    assert preview.isVisible() and preview._small.image is None
    running.resize(900, 580)  # the page in the smallest window
    QTest.qWait(20)
    assert preview._small.height() == SIZE and preview._small.width() >= SIZE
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


def test_the_help_makes_room_once_it_runs(page, live):
    assert page._stream.isVisible() and page._preview._small._words == NOT_LIVE
    live.now = replace(FRESH, character="ada")
    wait_for(page._stream.isHidden)
    page._outputs.help_wanted.emit()
    assert page._pages.currentIndex() == STREAM_TAB


def test_it_says_what_other_programs_receive(running, live):
    outputs, voice = running._outputs, running._voice
    wait_for(lambda: outputs._voice.words == "No sound")
    assert outputs._picture.words == "Sending" and voice._chip.words == "No sound goes out"
    live.now = replace(live.now, sends_sound=True)
    wait_for(lambda: outputs._voice.words == "Sending")
    assert voice._chip.words == "Sound goes out"
    assert "two separate sources" in running._top._words.text()
    live.now = None
    wait_for(lambda: outputs._voice.words == "Off")
    assert outputs._picture.words == "Off" and voice._chip.words == "Not live"


@pytest.mark.parametrize(
    ("changes", "sound"),
    [
        ({"sends_sound": True}, Sound.SENDING),
        ({"sends_sound": True, "muted": True}, Sound.MUTED),
        ({"sends_sound": True, "shown": False}, Sound.OFF),
        ({}, Sound.SILENT),
    ],
)
def test_what_happens_to_the_voice(changes, sound):
    assert sound_of(replace(FRESH, **changes)) is sound
    assert sound_of(None) is Sound.OFF


def test_the_level_is_only_asked_for_while_it_is_on():
    work, looks = Background(), []
    meter = LevelMeter(work, lambda: looks.append(True) or 0.5)
    meter.show()
    QTest.qWait(2 * LOOK_EVERY_MS)
    assert not looks and meter.lit == 0
    meter.set_on(True)
    wait_for(lambda: meter.lit == 3)
    meter.hide()
    assert meter.lit == 0 and not meter._timer.isActive()
    meter.close()
    work.close()


def test_the_voice_can_be_muted_and_heard_again(running, live):
    press(running._voice, "Mute")
    wait_for(lambda: running._voice._chip.words == "Muted")
    assert live.now.muted
    press(running._voice, "Unmute")
    wait_for(lambda: not live.now.muted)


def test_a_voice_preset_is_remembered_and_used_at_once(running, live):
    choose(running._voice._presets, "Giant")
    wait_for(lambda: live.now.preset == "giant")
    assert running._settings.value("live_preset") == "giant"
    choose(running._voice._presets, "Normal voice")
    wait_for(lambda: live.now.preset == NORMAL)
    assert running._settings.value("live_preset") is None


def test_a_preset_chosen_before_the_start_is_only_remembered(page, live):
    choose(page._voice._presets, "Robot")
    assert page._settings.value("live_preset") == "robot" and not live.asked
    page.hide()
    page.show()
    assert page._voice._presets.currentText() == "Robot"


def test_the_hotkeys_card_names_the_keys_and_leads_to_their_page(page):
    wanted = []
    page.hotkeys_wanted.connect(lambda: wanted.append(True))
    assert "off now" in page._hotkeys._words.text()
    page._settings.change("hotkeys.on", True)
    page.hide()
    page.show()
    assert "Ctrl+Alt+K" in page._hotkeys._words.text()
    press(page._hotkeys, "Open")
    assert wanted


def test_all_camera_choices_take_the_place_of_the_quick_ones(page):
    looks = page._looks
    body = looks._quick["body"]
    assert body.isVisible() and not looks._everything.isVisible()
    press(looks, "All camera choices")
    assert looks._everything.isVisible() and looks._grounds.isVisible()
    assert not body.isVisible()
    looks._everything.changed.emit({"body": "full"})
    press(looks, "Fewer choices")
    assert body.isVisible() and body.currentText() == "Full body"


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
    file, voice = str(tmp_path / "voice.wav"), running._voice
    live.now = replace(live.now, listening=Listening("microphone"))
    wait_for(lambda: not voice._back.isVisible())
    assert not voice._again.isVisible()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (file, ""))
    press(voice, "Play a recording…")
    wait_for(voice._back.isVisible)
    assert running._settings.value("live_recording") == file
    assert "voice.wav" in voice._hears.text()
    press(voice, "Use the microphone")
    wait_for(voice._again.isVisible)
    press(voice, "Play the last one again")
    wait_for(voice._back.isVisible)
    assert live.asked == [
        ("listening", Listening("recording", file)),
        ("listening", Listening("microphone", None)),
        ("listening", Listening("recording", file)),
    ]


def test_every_microphone_can_be_chosen_and_is_remembered(running, live):
    offered = running._voice._microphones
    names = [offered.itemText(place) for place in range(offered.count())]
    assert names == [WINDOWS_CHOICE, "Headset", "Desk"]
    choose(offered, "Desk")
    assert running._settings.value("live_microphone") == "Desk"
    choose(offered, WINDOWS_CHOICE)
    wait_for(lambda: len(live.asked) == 2)
    assert live.asked == [
        ("listening", Listening("microphone", "Desk")),
        ("listening", Listening("microphone", None)),
    ]
    assert running._settings.value("live_microphone") is None


def test_a_microphone_chosen_before_the_start_is_only_remembered(page, live):
    choose(page._voice._microphones, "Desk")
    assert page._settings.value("live_microphone") == "Desk" and not live.asked


def test_an_unplugged_microphone_stays_in_the_list(running, microphones):
    choose(running._voice._microphones, "Desk")
    microphones.pop()
    running._voice._microphones._list()
    assert running._voice._microphones.currentText() == "Desk (not connected)"


def test_a_webcam_is_chosen_remembered_and_watched(running, live):
    camera = running._camera
    assert not camera._webcams.isVisible() and not camera._try.isVisible()
    press(camera, "Start copying me")
    wait_for(camera._picture.isVisible)
    choose(camera._webcams, "Tripod")
    wait_for(lambda: len(live.asked) == 2)
    assert live.asked == [
        ("watching", Watching("webcam", None)),
        ("watching", Watching("webcam", "Tripod")),
    ]
    assert running._settings.value("live_camera") == "webcam"
    assert running._settings.value("live_webcam") == "Tripod"
    press(camera, "Stop copying me")
    wait_for(lambda: live.now.watching.to == "nothing")
    assert not camera._try.isVisible() and running._settings.value("live_camera") == "nothing"


def test_a_camera_chosen_before_the_start_is_only_remembered(page, live):
    press(page._camera, "Start copying me")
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
    press(camera, "Fix")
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
    press(running._camera, "Set by hand")
    wait_for(lambda: live.asked)
    live.asked.clear()
    slider = running._looks._everything._sliders["camera_angle"]
    slider.setSliderDown(True)
    slider.setSliderPosition(20)
    wait_for(lambda: live.asked == [("change_view", {"from_my_camera": False, "camera_angle": 20})])
    assert running._settings.value("live_view.camera_angle") == 0
    slider.setSliderPosition(42)
    slider.setSliderDown(False)
    wait_for(lambda: live.now.view["camera_angle"] == 42)
    assert running._settings.value("live_view.camera_angle") == 42


def test_before_the_start_the_camera_is_only_remembered(page, live):
    choose(page._looks._quick["camera_moves"], "Gentle")
    assert page._settings.value("live_view.camera_moves") == "gentle"
    assert not live.asked


def test_an_angle_is_only_chosen_by_hand_when_the_real_camera_does_not_give_it(page):
    choices = page._looks._everything
    assert all(part.isHidden() for part in choices._by_hand)
    assert not choices._from_yours.isHidden()
    press(page._camera, "Set by hand")
    assert not any(part.isHidden() for part in choices._by_hand)
    assert choices._from_yours.isHidden()


def test_the_character_can_be_filmed_from_where_the_real_camera_stands(running, live):
    camera = running._camera
    assert camera._place._segments[MINE].isChecked() and camera._mirror.isEnabled()
    running._looks._everything.changed.emit({"camera_angle": 20})
    assert running._settings.value("live_view.from_my_camera") is False
    assert camera._mirror.isEnabled() and camera._place._segments[CHOSEN].isChecked()
    press(camera, "Match my camera")
    assert running._settings.value("live_view.from_my_camera") is True
    assert running._settings.value("live_view.camera_angle") == 0
    wait_for(lambda: live.now.view["from_my_camera"])


def test_mirror_and_strength_are_saved_and_sent(running, live):
    camera = running._camera
    press(camera, "Set by hand")
    wait_for(lambda: live.asked)
    live.asked.clear()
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
    wait_for(camera._start.isVisible)
    press(camera, "Start copying me")
    wait_for(lambda: live.asked == [("watching", Watching("webcam", "Tripod"))])


def test_without_a_webcam_it_says_so_and_waits_for_one(running, live, webcams):
    plugged = webcams.pop()
    webcams.clear()
    camera = running._camera
    press(camera, "Start copying me")
    assert camera._no_webcam.isVisible() and not camera._try.isVisible()
    webcams.append(plugged)
    camera._webcams._list_again()
    wait_for(lambda: live.now.watching == Watching("webcam", None))
    assert camera._webcams.isVisible() and not camera._no_webcam.isVisible()


def test_the_place_of_the_voice_file_can_be_copied():
    part = VoiceFile()
    assert not part.findChildren(QLabel)
    press(part, "Copy the place of the file")
    assert QGuiApplication.clipboard().text() == str(VOICE_PAGE)
    assert part._copy.text() == "Copied"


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
