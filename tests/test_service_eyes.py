"""Opening, losing and closing a camera, with stand-ins for the camera process and the phone."""

import time
from threading import Event

import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.camera.pictures import Camera
from characteranimator.camera.seen import FaceSeen
from characteranimator.service import eyes as eyes_module
from characteranimator.service.client import Watching
from characteranimator.service.eyes import NO_CAMERA, Eyes, UsualCamera, usual_camera, usual_eyes

FACE = FaceSeen(0.0, {}, 0.0, 0.0, 0.0)
WEBCAM, PHONE = Watching("webcam", "Cam"), Watching("phone", "back")


class MadeUpCameras:
    """Makes the watchers and phones, and notes in order what happens to them."""

    def __init__(self):
        self.happened, self.watcher, self.phone = [], None, None
        self.refusal: AppError | None = None  # of the phone, once
        self.first_picture: bytes | None = b"jpeg"
        self.may_open = Event()
        self.may_open.set()

    def make_watcher(self):
        self.watcher = MadeUpWatcher(self)
        return self.watcher

    def make_phone(self):
        self.phone = MadeUpPhone(self)
        return self.phone


class MadeUpWatcher:
    def __init__(self, cameras):
        self._cameras = cameras
        self.seen, self.picture, self.problem = FACE, cameras.first_picture, ""

    def start(self, camera) -> None:
        self._cameras.happened.append(camera)

    def stop(self) -> None:
        self._cameras.happened.append("stop")


class MadeUpPhone:
    def __init__(self, cameras):
        self._cameras, self.problem = cameras, ""

    def open(self, side) -> int:
        self._cameras.happened.append(f"open {side}")
        self._cameras.may_open.wait(10)
        refusal, self._cameras.refusal = self._cameras.refusal, None
        if refusal:
            raise refusal
        return 4711

    def close(self) -> None:
        self._cameras.may_open.set()
        self._cameras.happened.append("close")


@pytest.fixture
def cameras():
    return MadeUpCameras()


@pytest.fixture
def eyes(cameras, monkeypatch):
    monkeypatch.setattr(eyes_module, "AGAIN_S", 0.05)
    monkeypatch.setattr(eyes_module, "LOOK_EVERY_S", 0.01)
    monkeypatch.setattr(eyes_module, "PATIENCE_S", 0.03)
    eyes = Eyes(cameras.make_watcher, cameras.make_phone)
    yield eyes
    cameras.may_open.set()
    eyes.close()
    eyes.wait_until_closed(10)


def wait_for(happened) -> None:
    end = time.monotonic() + 10
    while not happened():
        assert time.monotonic() < end, "it never happened"
        time.sleep(0.005)


def test_a_webcam_is_watched_until_nothing_is_wanted(eyes, cameras):
    eyes.watch(WEBCAM)
    wait_for(lambda: eyes.seen is FACE)
    assert eyes.picture == b"jpeg" and eyes.problem == ""
    cameras.watcher.problem = "Another program uses the camera"
    assert eyes.problem == "Another program uses the camera."
    eyes.watch(NO_CAMERA)
    assert eyes.seen is None and eyes.picture is None and eyes.problem == ""
    wait_for(lambda: cameras.happened == [Camera("webcam", "Cam"), "stop"])


def test_a_phone_that_takes_long_holds_nobody_up(eyes, cameras):
    cameras.may_open.clear()
    eyes.watch(PHONE)
    wait_for(lambda: cameras.happened == ["open back"])
    assert eyes.seen is None
    cameras.refusal = AppError("The phone's camera was switched off")
    eyes.watch(WEBCAM)  # makes the phone give up
    wait_for(lambda: eyes.seen is FACE)
    assert eyes.problem == ""
    assert cameras.happened[0] == "open back" and "close" in cameras.happened
    assert cameras.happened[-1] == Camera("webcam", "Cam")


def test_a_phone_that_cannot_be_opened_is_told_and_tried_again(eyes, cameras):
    cameras.may_open.clear()
    cameras.refusal = AppError("There is no phone", "Plug it in")
    told = []
    tell = eyes._tell
    eyes._tell = lambda wish, trouble: told.append(trouble) or tell(wish, trouble)
    eyes.watch(PHONE)
    cameras.may_open.set()
    wait_for(lambda: eyes.seen is FACE)
    assert told[0] == "There is no phone. Plug it in."
    wait_for(lambda: eyes.problem == "")


@pytest.mark.parametrize("part", ["phone", "watcher"])
def test_a_lost_phone_is_opened_again(eyes, cameras, part):
    eyes.watch(PHONE)
    wait_for(lambda: eyes.seen is FACE)
    getattr(cameras, part).problem = "The phone is gone"
    wait_for(lambda: cameras.happened.count("open back") == 2 and eyes.seen is FACE)
    assert cameras.happened[:4] == ["open back", Camera("phone", "4711"), "stop", "close"]
    wait_for(lambda: eyes.problem == "")


def test_the_reason_stays_until_the_phone_gives_a_picture(eyes, cameras, monkeypatch):
    monkeypatch.setattr(eyes_module, "PATIENCE_S", 60)
    cameras.first_picture = None
    eyes.watch(PHONE)
    wait_for(lambda: Camera("phone", "4711") in cameras.happened)
    cameras.phone.problem = "Another app uses the camera"
    wait_for(lambda: cameras.happened.count(Camera("phone", "4711")) == 2)
    cameras.watcher.problem = "There is no picture"
    assert eyes.problem == "Another app uses the camera."
    cameras.watcher.problem, cameras.watcher.picture = "", b"jpeg"
    wait_for(lambda: eyes.problem == "")


def test_closing_puts_the_camera_away(eyes, cameras):
    eyes.watch(PHONE)
    wait_for(lambda: eyes.seen is FACE)
    eyes.close()
    eyes.wait_until_closed(10)
    assert not eyes._thread.is_alive()
    assert cameras.happened[-2:] == ["stop", "close"]


def test_the_settings_say_which_camera_is_usual(tmp_path):
    settings = SettingsStore(tmp_path / "config.yaml")
    assert usual_camera(settings) == UsualCamera()
    settings.change("live_camera", "phone")
    settings.change("live_phone_side", "back")
    settings.change("live_mirror", False)
    settings.change("live_face_strength", 1.5)
    assert usual_camera(settings) == UsualCamera(PHONE, False, 1.5)
    settings.change("live_camera", "webcam")
    settings.change("live_webcam", "Cam")
    assert usual_camera(settings).watching == WEBCAM


def test_without_ffmpeg_it_says_where_to_get_it(tmp_path, monkeypatch):
    monkeypatch.setattr(eyes_module, "locate", lambda *_: None)
    eyes = usual_eyes(SettingsStore(tmp_path / "config.yaml"), tmp_path)
    eyes.watch(WEBCAM)
    wait_for(lambda: eyes.problem)
    assert eyes.problem == "FFmpeg was not found. Open Health Check to set it up."
    eyes.close()
    eyes.wait_until_closed(10)
