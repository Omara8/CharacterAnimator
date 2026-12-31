"""The guide to an Android phone as a camera. No adb runs and no phone is needed."""

import time
from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.camera.adb import Phone, PhoneState
from characteranimator.downloads.items import ItemStatus, State
from characteranimator.service.client import Watching
from characteranimator.window import phone_guide
from characteranimator.window.background import Background
from characteranimator.window.live_camera import LiveCamera
from characteranimator.window.models_work import ModelWork
from characteranimator.window.phone_guide import (
    ACCEPT,
    ALLOW,
    NO_ANSWER,
    NOT_FOUND,
    PATIENCE_LOOKS,
    PhoneGuide,
    PhoneSearch,
    PhonesFound,
)
from fake_downloads import ITEMS, FakeDownloads, item
from fake_live import FRESH

NOBODY = PhonesFound(has_adb=True)
GOOD = Phone("1", "Test phone", PhoneState.READY, 12)
ASKS = Phone("1", "", PhoneState.NOT_ALLOWED, None)
CAMERA_ITEMS = (
    item("mediapipe-face"),
    item("phone-camera", needs=("mediapipe-face",)),
    item("adb"),
)


class FaceDownloads(FakeDownloads):
    """Also offers what a camera needs. Nothing of that is here yet."""

    def __init__(self):
        super().__init__(is_complete=True)
        self.states |= {each.id: State.MISSING for each in CAMERA_ITEMS}

    def statuses(self):
        return [ItemStatus(each, self.states[each.id]) for each in (*ITEMS, *CAMERA_ITEMS)]

    def with_needs(self, ids):
        wanted = set(ids)
        return [each for each in CAMERA_ITEMS if each.id in wanted and self._can_get(each)]


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def background():
    work = Background()
    yield work
    work.close()


@pytest.fixture
def guide(background):
    """Shows what a test hands to it; its own looks have ended."""
    result = PhoneGuide(background, lambda: NOBODY)
    result.show()
    wait_for(lambda: result._found is not None)
    result._timer.stop()
    yield result
    result.close()


@pytest.fixture
def phones():
    """What a look finds; a test replaces the only entry."""
    return [NOBODY]


@pytest.fixture
def camera(tmp_path, background, phones):
    settings = SettingsStore(tmp_path / "config.yaml")
    work = ModelWork(FaceDownloads(), background)
    result = LiveCamera(settings, background, work, lambda: None, lambda: phones[0])
    result.asked = []
    result.watch_wanted.connect(lambda to, name: result.asked.append((to, name)))
    result.resize(536, 640)
    result.show()
    work.refresh()
    wait_for(lambda: work.statuses)
    yield result
    result.close()


def wait_for(happened, seconds: float = 10) -> None:
    end = time.monotonic() + seconds
    while not happened():
        assert time.monotonic() < end, "it never happened"
        QTest.qWait(5)
        time.sleep(0.005)  # lets the background work


def press(widget, words: str) -> None:
    next(b for b in widget.findChildren(QPushButton) if b.text() == words).click()


def use_phone(camera) -> None:
    camera._sources.picked.emit("phone")
    press(camera, "Start copying me")


def test_the_guide_moves_on_with_the_phone(guide):
    assert guide._steps.isVisible() and guide._allow._title.text() == ALLOW
    guide._take(PhonesFound(True, (ASKS,)))
    assert guide._allow._title.text() == ACCEPT and not guide._plug._how.isVisible()
    guide._take(PhonesFound(True, (ASKS, GOOD)))
    assert guide.is_ready and guide._name.text() == "Test phone" and guide._ready.isVisible()
    assert not guide._steps.isVisible() and not guide._trouble.isVisible()
    guide._take(NOBODY)
    assert not guide.is_ready and guide._steps.isVisible()


def test_it_says_why_a_phone_cannot_be_used(guide):
    guide._take(PhonesFound(True, (replace(GOOD, android=10),)))
    assert "Android 10" in guide._trouble.words and "Android 12" in guide._trouble.words
    assert not guide.is_ready
    guide._take(PhonesFound(True, (replace(GOOD, state=PhoneState.OFFLINE, android=None),)))
    assert guide._trouble.words == NO_ANSWER
    guide._take(PhonesFound(True, problem="It failed. Try again."))
    assert guide._trouble.words == "It failed. Try again."


def test_more_help_comes_when_no_phone_is_found_for_a_while(guide):
    guide._take(PhonesFound(True, (ASKS,)))
    for _look in range(PATIENCE_LOOKS - 1):
        guide._take(NOBODY)
    assert not guide._trouble.isVisible()
    guide._take(NOBODY)
    assert guide._trouble.words == NOT_FOUND and guide._trouble.isVisible()


def test_it_only_looks_while_it_can_be_seen(background):
    looks = []
    guide = PhoneGuide(background, lambda: looks.append(True) or NOBODY)
    assert not looks
    guide.show()
    wait_for(lambda: guide._found is not None)
    assert looks and guide._timer.isActive()
    guide.hide()
    assert not guide._timer.isActive()


def test_a_slow_look_is_not_started_twice(guide):
    looks = []
    guide._is_looking, guide._look = True, lambda: looks.append(True) or NOBODY
    guide._look_again()
    QTest.qWait(50)
    assert not looks


def test_the_search_keeps_one_adb_and_goes_on_after_a_failure(monkeypatch):
    made = []

    class OnceFailing:
        def __init__(self, program):
            made.append(program)
            self._answers = [AppError("It does not answer", "Connect the phone again"), [GOOD]]

        def phones(self):
            answer = self._answers.pop(0)
            if isinstance(answer, AppError):
                raise answer
            return answer

    search = PhoneSearch(lambda: Path("models"))
    monkeypatch.setattr(phone_guide, "find_adb", lambda _folder: None)
    assert search.look() == PhonesFound(has_adb=False)
    monkeypatch.setattr(phone_guide, "find_adb", lambda folder: folder / "adb.exe")
    monkeypatch.setattr(phone_guide, "Adb", OnceFailing)
    assert search.look().problem == "It does not answer. Connect the phone again."
    assert search.look() == PhonesFound(True, (GOOD,))
    assert len(made) == 1


def test_only_what_is_missing_is_offered(camera, phones):
    assert not camera._get.isVisible()
    phones[0] = PhonesFound(has_adb=False)
    use_phone(camera)
    wait_for(lambda: camera._guide.lacks_adb)
    assert [each.id for each in camera._get._getting] == ["mediapipe-face", "phone-camera", "adb"]
    phones[0] = NOBODY
    camera._guide._look_again()
    wait_for(lambda: not camera._guide.lacks_adb)
    assert [each.id for each in camera._get._getting] == ["mediapipe-face", "phone-camera"]
    press(camera, "Stop copying me")
    assert not camera._get.isVisible()


def test_the_phone_is_used_as_soon_as_everything_is_ready(camera, phones):
    camera.show_state(FRESH)
    use_phone(camera)
    press(camera._get, camera._get._get.text())
    wait_for(lambda: not camera._get.is_needed)
    assert camera.asked == [("nothing", None)] and not camera._try.isVisible()
    phones[0] = PhonesFound(True, (GOOD,))
    camera._guide._look_again()
    wait_for(lambda: camera._guide.is_ready)
    assert camera.asked[1:] == [("phone", "front")]
    camera.show_state(replace(FRESH, watching=Watching("phone", "front")))
    assert camera._side.isVisible() and camera._picture.isVisible()
    press(camera, "Back")
    assert camera.asked[2:] == [("phone", "back")]
