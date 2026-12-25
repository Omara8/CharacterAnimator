"""The app's sign: as an icon, in every size, and talking while something is being waited for."""

import importlib.util
from pathlib import Path

import pytest
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QWidget

from characteranimator.window.logo import FULL, ICON_SIZES, SIMPLE, app_icon, symbol_for
from characteranimator.window.look import apply_look
from characteranimator.window.material.motion import Motion
from characteranimator.window.talking_logo import TalkingLogo, loudness, openness

INSTALLER = Path(__file__).parents[1] / "installer"
MOMENTS = [step / 200 for step in range(200)]


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window():
    window = QWidget()
    window.show()
    yield window
    window.close()


def sizes(icon: QIcon) -> list[int]:
    return sorted(size.width() for size in icon.availableSizes())


def test_the_app_shows_its_own_icon_in_every_size(app):
    apply_look(app)
    assert sizes(app.windowIcon()) == sizes(app_icon()) == list(ICON_SIZES)


def test_the_icon_file_of_the_shortcuts_shows_the_logo_as_it_is_now():
    spec = importlib.util.spec_from_file_location("make_icon", INSTALLER / "make_icon.py")
    maker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maker)
    assert sizes(QIcon(str(maker.ICON))) == list(ICON_SIZES)
    assert maker.ICON.read_bytes() == maker.icon_bytes(), "run installer/make_icon.py"


def test_small_signs_are_simpler():
    assert (symbol_for(16), symbol_for(40), symbol_for(48)) == (SIMPLE, SIMPLE, FULL)


@pytest.mark.parametrize("bar", range(len(FULL.bars)))
def test_the_voice_stays_in_range_and_starts_over_without_a_jump(bar):
    assert all(0 <= loudness(turn, bar) <= 1 for turn in MOMENTS)
    assert loudness(0, bar) == pytest.approx(loudness(1, bar))


def test_the_eye_shuts_once_and_is_open_when_it_starts_over():
    shut = [turn for turn in MOMENTS if openness(turn) < 0.2]
    assert shut
    assert max(shut) - min(shut) < 0.05
    assert openness(0) == openness(1) == 1


def test_the_sign_talks_only_while_it_can_be_seen(window, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", True)
    sign = TalkingLogo(40)
    sign.setParent(window)
    assert not sign._clock.is_moving
    sign.show()
    assert sign._clock.is_moving
    window.hide()
    assert not sign._clock.is_moving


def test_the_sign_stands_still_when_windows_shows_no_animations(window, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", False)
    sign = TalkingLogo(40)
    sign.setParent(window)
    sign.show()
    assert not sign._clock.is_moving
    first = sign.grab().toImage()
    assert first == sign.grab().toImage()
