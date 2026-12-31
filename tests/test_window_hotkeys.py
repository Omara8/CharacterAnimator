"""The Hotkeys page and the reminder. No key is taken from Windows and nothing is started."""

import time

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.hotkey_settings import Hotkey, ReminderSettings
from characteranimator.app.hotkeys import MOVES, VOICE, HotkeyLibrary, Reminder
from characteranimator.app.settings_store import SettingsStore
from characteranimator.performance.tags import Tag
from characteranimator.service import reminder_window
from characteranimator.service.reminder_window import SMALLEST, Line, ReminderWindow, fitted
from characteranimator.window import hotkeys_page
from characteranimator.window.background import Background
from characteranimator.window.hotkey_cards import CLOSE
from characteranimator.window.hotkeys_page import HotkeysPage
from characteranimator.window.keys_remote import KeysRemote
from characteranimator.window.material.switch import Switch
from reachable import assert_reachable, settle

CTRL_ALT = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier


class FakeSwitch:
    def __init__(self, library: HotkeyLibrary):
        self._library = library
        self.asked, self.others = [], set()

    def turn_on(self) -> None:
        self._library.turn(True)

    def turn_off(self) -> None:
        self._library.turn(False)

    def mend(self) -> None:
        self.asked.append("mend")

    def rest(self) -> None:
        self.asked.append("rest")

    def go_on(self) -> None:
        self.asked.append("go on")

    def taken(self) -> set[str]:
        return self.others


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_words_to_windows(monkeypatch):
    monkeypatch.setattr(reminder_window, "leave_out_of_recordings", lambda _window: False)


@pytest.fixture
def library(tmp_path):
    return HotkeyLibrary(SettingsStore(tmp_path / "config.yaml"))


@pytest.fixture
def switch(library):
    return FakeSwitch(library)


@pytest.fixture
def page(tmp_path, switch):
    work = Background()
    remote = KeysRemote(switch, work)
    characters = CharacterLibrary(tmp_path / "puppets", {})
    page = HotkeysPage(SettingsStore(tmp_path / "config.yaml"), characters, remote)
    page.resize(1200, 800)
    page.show()
    wait_for(lambda: "mend" in switch.asked)
    yield page
    page.close()
    work.close()
    page.deleteLater()


def wait_for(check) -> None:
    end = time.monotonic() + 10
    while not check():
        assert time.monotonic() < end
        QApplication.processEvents()


def line_of(page: HotkeysPage, group: str, value: str):
    return next(one for one in page._groups[group].lines if one.hotkey.value == value)


def press(field, code: int, held=CTRL_ALT) -> None:
    """As Windows tells it with an Arabic keyboard: only the number of the key is the same."""
    letter = Qt.Key.Key_unknown
    field.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, letter, held, 0, code, 0))


def test_new_keys_are_pressed_and_saved(page, library, switch):
    field = line_of(page, MOVES, "wave").field
    field.listen()
    press(field, ord("9"))
    assert Hotkey(action="move", value="wave", keys="Ctrl+Alt+9") in library.now.in_use
    wait_for(lambda: switch.asked[-2:] == ["rest", "go on"])


def test_keys_that_are_used_already_are_refused_and_it_goes_on_listening(page, library):
    line = line_of(page, MOVES, "wave")
    before = library.now
    line.field.listen()
    press(line.field, ord("2"))
    assert line.field.is_listening and "“Shrug”" in line._advice.text()
    press(line.field, ord("C"), Qt.KeyboardModifier.ControlModifier)
    assert "cannot be a hotkey" in line._advice.text()
    assert library.now == before
    line.field.rest()


def test_a_fixed_hotkey_only_loses_its_keys_and_another_one_goes(page, library):
    line_of(page, VOICE, "normal").field.cleared.emit()
    line_of(page, VOICE, "giant").field.cleared.emit()
    assert line_of(page, VOICE, "normal").hotkey.keys is None
    assert "giant" not in [one.value for one in library.now.in_use]


def test_keys_of_another_program_are_marked(page, switch):
    switch.others = {"Ctrl+Alt+R"}
    page._remote.look()
    chip = line_of(page, VOICE, "robot")._chip
    wait_for(lambda: chip.words == "Used by another program")
    assert not chip.isHidden()


def test_a_preset_that_was_removed_is_marked(page, library):
    library.add(Hotkey(action="preset", value="own 1", keys="Ctrl+Alt+P"))
    page._refresh()
    assert line_of(page, VOICE, "own 1")._chip.words == "No longer there"


def test_an_added_move_asks_for_its_keys(page, library, monkeypatch):
    chosen = Tag("point at you", "move", "", "")
    monkeypatch.setattr(hotkeys_page, "pick_tag", lambda *_words: chosen)
    page._ask_for_move()
    settle()
    assert Hotkey(action="move", value="point at you") in library.now.in_use
    line = line_of(page, MOVES, "point at you")
    assert line.field.is_listening
    line.field.rest()


def test_the_switch_shows_what_is_true(page, library):
    page.findChild(Switch).click()
    wait_for(lambda: page.findChild(Switch).isEnabled())
    assert library.now.on and page.findChild(Switch).isChecked()


def test_trying_the_reminder_shows_and_closes_it(page):
    page._try_reminder()
    window = page._shown_reminder
    assert window.isVisible() and page._reminder._try.text() == CLOSE
    page._try_reminder()
    assert page._shown_reminder is None


def test_everything_can_be_reached(page):
    assert_reachable(page, "Hotkeys")


def test_the_reminder_never_takes_the_mouse_or_the_keyboard():
    window = ReminderWindow(Reminder("", {}), ReminderSettings())
    for flag in ("WindowTransparentForInput", "WindowDoesNotAcceptFocus", "WindowStaysOnTopHint"):
        assert window.windowFlags() & getattr(Qt.WindowType, flag)
    assert window.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("screen", [QRect(0, 0, 1920, 1040), QRect(-1280, 300, 1280, 680)])
def test_the_reminder_is_slim_and_at_its_side(side, screen):
    reminder = Reminder("Ctrl + Alt", {"Moves": [("Wave", "1"), ("Shrug", "2")]})
    place = ReminderWindow(reminder, ReminderSettings(side=side)).place_on(screen)
    assert screen.contains(place)
    assert place.width() <= max(screen.width() / 8, 168)
    assert (place.center().x() < screen.center().x()) == (side == "left")


def test_a_long_list_gets_smaller_and_then_says_how_many_are_left_out():
    lines = [Line(f"Move {number}", str(number)) for number in range(100)]
    few, sizes = fitted(lines[:20], 240, 500)
    assert len(few) == 20 and sizes.height(few) <= 500
    some, sizes = fitted(lines, 240, 500)
    assert sizes == SMALLEST and sizes.height(some) <= 500
    assert some[-1].words == f"and {100 - (len(some) - 1)} more"
