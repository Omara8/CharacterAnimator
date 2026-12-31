"""The hotkeys' own process, with a stand-in for Windows: no key is taken and nothing starts."""

import queue
import subprocess
import sys
import threading
from dataclasses import replace

import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.hotkey_settings import STREAMING, Hotkey
from characteranimator.app.hotkeys import HotkeyLibrary
from characteranimator.app.key_names import read_keys
from characteranimator.app.settings_store import SettingsStore
from characteranimator.service.client import CharacterName, LiveChoices, Watching
from characteranimator.service.held_keys import HeldKeys
from characteranimator.service.key_actions import KeyActions, KeyWorker
from characteranimator.service.key_switch import KeySwitch
from characteranimator.service.keys import KeyListener, ReminderSwitch
from characteranimator.service.keys_door import KeysLine, answer_callers, held_port
from fake_live import FRESH, FakeLive

ON_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Hotkeys are for Windows")
PATIENCE_S = 10
WAVE, REMINDER = read_keys("Ctrl+Alt+1"), read_keys("Ctrl+Alt+K")


class FakeWindows:
    """`others` are the keys that another program has."""

    def __init__(self):
        self.others, self.held = set(), set()
        self._news = queue.SimpleQueue()

    def take(self, keys) -> bool:
        if keys in self.others:
            return False
        self.held.add(keys)
        return True

    def give_back(self, keys) -> None:
        self.held.remove(keys)

    def next_pressed(self, _wait_ms):
        return self._news.get(timeout=PATIENCE_S)

    def wake(self) -> None:
        self._news.put(None)

    def press(self, keys) -> None:
        self._news.put(keys)


class FakeReminder:
    def __init__(self):
        self.done = []

    def press(self) -> None:
        self.done.append("press")

    def close(self) -> None:
        self.done.append("close")


class FakeEntry:
    on = False

    def turn_on(self) -> None:
        self.on = True

    def turn_off(self) -> None:
        self.on = False


class Live(FakeLive):
    def choices(self) -> LiveChoices:
        people = (CharacterName("ada", "Ada"), CharacterName("bob", "Bob"))
        return LiveChoices((), (), people, ())

    def start(self) -> None:
        super().start("ada")


@pytest.fixture
def settings(tmp_path):
    return SettingsStore(tmp_path / "config.yaml")


@pytest.fixture
def library(settings):
    library = HotkeyLibrary(settings)
    library.turn(True)
    return library


@pytest.fixture
def running(settings, library):
    """A listener in a thread, behind a door at a free port."""
    assert library.now.on
    windows, reminder, asked = FakeWindows(), FakeReminder(), queue.SimpleQueue()
    door = held_port(0)
    listener = KeyListener(windows, settings, asked.put, reminder)
    thread = threading.Thread(target=listener.run, args=(door.close,), daemon=True)
    thread.start()
    threading.Thread(target=answer_callers, args=(door, listener), daemon=True).start()
    line = KeysLine(door.getsockname()[1])
    assert line.look() == []
    yield windows, reminder, asked, line, thread
    line.stop()
    thread.join(PATIENCE_S)


def test_keys_of_other_programs_are_known_and_tried_again():
    windows = FakeWindows()
    windows.others = {WAVE}
    keys = HeldKeys(windows)
    keys.want({WAVE, REMINDER})
    assert keys.taken == {WAVE} and windows.held == {REMINDER}
    windows.others = set()
    keys.refresh()
    assert not keys.taken and windows.held == {WAVE, REMINDER}


def test_resting_keys_reach_the_program_in_front_until_the_last_one_goes_on():
    windows = FakeWindows()
    keys = HeldKeys(windows)
    keys.want({WAVE})
    keys.rest()
    keys.rest()
    keys.go_on()
    keys.want({REMINDER})
    assert not windows.held
    keys.go_on()
    assert windows.held == {REMINDER}


@ON_WINDOWS
def test_a_press_is_handed_on(running):
    windows, reminder, asked, line, _thread = running
    windows.press(WAVE)
    assert asked.get(timeout=PATIENCE_S).value == "wave"
    windows.press(REMINDER)
    line.look()
    assert reminder.done == ["press"]


@ON_WINDOWS
def test_changed_keys_count_at_once(running, library):
    windows, _reminder, _asked, line, _thread = running
    moved = read_keys("Ctrl+Alt+7")
    windows.others = {moved}
    library.set_keys(Hotkey(action="move", value="wave", keys="Ctrl+Alt+1"), str(moved))
    assert line.look() == [str(moved)]
    assert WAVE not in windows.held


@ON_WINDOWS
def test_damaged_settings_leave_the_keys_as_they_were(running, settings):
    windows, _reminder, _asked, line, thread = running
    settings.path.write_text("hotkeys: [", encoding="utf-8")
    assert line.look() == []
    assert WAVE in windows.held and thread.is_alive()


@ON_WINDOWS
def test_keys_rest_while_someone_presses_new_ones(running):
    windows, _reminder, _asked, line, _thread = running
    line.rest()
    assert not windows.held
    line.go_on()
    assert WAVE in windows.held


@ON_WINDOWS
def test_it_ends_when_told_and_gives_everything_back(running):
    windows, reminder, _asked, line, thread = running
    line.stop()
    thread.join(PATIENCE_S)
    assert not windows.held and not thread.is_alive()
    assert reminder.done == ["close"]
    assert line.look() is None


@ON_WINDOWS
def test_it_ends_when_the_settings_say_so(running, library):
    windows, _reminder, _asked, _line, thread = running
    library.turn(False)
    windows.wake()
    thread.join(PATIENCE_S)
    assert not thread.is_alive() and not windows.held


@ON_WINDOWS
def test_there_is_only_one():
    first = held_port(0)
    assert held_port(first.getsockname()[1]) is None
    first.close()


@pytest.fixture
def live():
    return Live()


@pytest.fixture
def press(live, settings):
    actions = KeyActions(live, settings)
    return lambda action, value=None: actions.do(Hotkey(action=action, value=value))


def test_only_start_does_something_while_nobody_is_live(live, press):
    press("move", "wave")
    press("mute")
    assert not live.asked
    press("live")
    press("live")
    assert live.asked == [("start", "ada"), ("quit",)]


def test_a_hidden_character_comes_back_instead_of_ending(live, press):
    live.now = replace(FRESH, shown=False)
    press("live")
    assert live.asked == [("shown", True)]


def test_the_next_character_follows_the_last_one_with_the_first(live, press):
    live.now = replace(FRESH, character="ada")
    press("character")
    press("character")
    press("character", "ada")  # is there already
    assert live.asked == [("character", "bob"), ("character", "ada")]


def test_switches_go_on_and_off(live, press, settings):
    settings.change("live_camera", "phone")
    settings.change("live_phone_side", "back")
    live.now = FRESH
    for action in ("mute", "mute", "face", "face"):
        press(action)
    assert live.asked == [
        ("mute", True),
        ("mute", False),
        ("watching", Watching("phone", "back")),
        ("watching", Watching("nothing")),
    ]


def test_a_camera_that_was_removed_is_refused(live, press):
    live.now = FRESH
    press("camera", "left")
    assert live.now.view["camera_angle"] == 35
    with pytest.raises(AppError, match="no camera"):
        press("camera", "close")


def test_pressing_again_while_it_starts_adds_nothing():
    begun, go_on, done = threading.Event(), threading.Event(), queue.SimpleQueue()

    def do(hotkey: Hotkey) -> None:
        begun.set()
        go_on.wait(PATIENCE_S)
        done.put(hotkey.action)
        if hotkey.action == "live":
            raise AppError("It did not start")

    worker = KeyWorker(do)
    worker.ask(Hotkey(action="live"))
    assert begun.wait(PATIENCE_S)
    worker.ask(Hotkey(action="live"))
    worker.ask(Hotkey(action="mute"))
    go_on.set()
    assert [done.get(timeout=PATIENCE_S) for _ in range(2)] == ["live", "mute"]
    assert done.empty()


class FakeProcess:
    ended = None

    def poll(self):
        return self.ended

    def terminate(self) -> None:
        self.ended = 1


def test_the_same_keys_close_the_reminder():
    started = []

    def start() -> FakeProcess:
        started.append(FakeProcess())
        return started[-1]

    reminder = ReminderSwitch(start)
    reminder.press()
    reminder.press()
    assert started[0].ended
    reminder.press()
    started[1].ended = 0  # it went by itself
    reminder.press()
    assert len(started) == 3


class FakeLine:
    """The process answers once it was started."""

    def __init__(self):
        self.runs = False

    def look(self):
        return [] if self.runs else None

    def start(self) -> None:
        self.runs = True

    def stop(self) -> None:
        self.runs = False


@pytest.fixture
def switch(library):
    library.turn(False)
    line, entry, windows = FakeLine(), FakeEntry(), FakeWindows()
    return KeySwitch(library, line, entry, line.start, lambda: windows), line, entry, windows


def test_turning_on_and_off_covers_the_start_with_windows(switch, library):
    keys, line, entry, _windows = switch
    keys.turn_on()
    assert library.now.on and line.runs and entry.on
    line.runs = entry.on = False
    keys.mend()
    assert line.runs and entry.on
    keys.turn_off()
    assert not (library.now.on or line.runs or entry.on)
    keys.mend()
    assert not line.runs


def test_a_start_that_fails_leaves_everything_off(switch, library):
    keys, _line, entry, _windows = switch

    def refuse() -> None:
        raise AppError("Windows did not allow this")

    entry.turn_on = refuse
    with pytest.raises(AppError, match="did not allow"):
        keys.turn_on()
    assert not library.now.on


def test_taken_keys_are_found_while_hotkeys_are_off(switch):
    keys, _line, _entry, windows = switch
    windows.others = {WAVE}
    assert keys.taken() == {"Ctrl+Alt+1"}
    assert not windows.held


def test_listening_loads_no_qt_and_no_numpy():
    code = (
        "import sys, characteranimator.service.keys;"
        "print([name for name in ('PySide6', 'numpy', 'moderngl') if name in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"


def test_the_suggested_set_is_the_one_in_use(library):
    assert library.now.current == STREAMING
