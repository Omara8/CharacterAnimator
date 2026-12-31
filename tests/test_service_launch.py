"""Starting the live service, and telling it something from the command line."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.service import launch, starting, support

ON_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own way of starting")


class FakeClient:
    """Notes every call. Starting makes it run."""

    def __init__(self, is_running: bool):
        self._runs, self.asked = is_running, []

    def is_running(self) -> bool:
        return self._runs

    def __getattr__(self, name):
        def ask(*words, **more):
            self.asked.append((name, *words, *more.items()))
            self._runs = name != "quit"

        return ask


@pytest.fixture(autouse=True)
def supported(monkeypatch):
    for module in (launch, starting):
        monkeypatch.setattr(module, "LIVE_IS_SUPPORTED", True)


@pytest.fixture
def client(monkeypatch):
    client = FakeClient(is_running=False)
    monkeypatch.setattr(launch, "LiveClient", lambda: client)
    return client


@pytest.fixture
def running(client):
    client.show(True)
    client.asked.clear()
    return client


@pytest.mark.parametrize(
    ("words", "asked"),
    [
        ("move point at you", ("play", "point at you")),
        ("mood happy", ("set_mood", "happy")),
        ("ground clear", ("set_ground", "clear")),
        ("mute", ("mute", True)),
        ("unmute", ("mute", False)),
        ("listen nothing", ("listen", "nothing", None)),
        ("listen microphone Desk (USB)", ("listen", "microphone", "Desk (USB)")),
        ("watch webcam Cam (USB)", ("watch", "webcam", "Cam (USB)")),
        ("watch phone back", ("watch", "phone", "back")),
        ("watch nothing", ("watch", "nothing", None)),
        ("straight", ("look_straight",)),
        ("view camera_angle 30", ("change_view", ("camera_angle", 30))),
        ("view camera_zoom 1.2", ("change_view", ("camera_zoom", 1.2))),
        ("view microphone true", ("change_view", ("microphone", True))),
        ("view looks_at screen", ("change_view", ("looks_at", "screen"))),
        ("match", ("change_view", ("from_my_camera", True))),
        ("show", ("show", True)),
        ("hide", ("show", False)),
    ],
)
def test_a_command_starts_the_service_when_needed(client, words, asked):
    launch.main(words.split(" "))
    assert client.asked == [("start",), asked]


def test_a_view_without_a_value_is_explained(client):
    with pytest.raises(SystemExit, match="live view camera_angle 30"):
        launch.main(["view", "camera_angle"])
    assert ("change_view",) not in client.asked


def test_a_recording_is_found_from_where_the_command_was_typed(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    launch.main(["listen", "recording", "my voice.wav"])
    assert client.asked[-1] == ("listen", "recording", str(tmp_path / "my voice.wav"))


def test_without_a_name_the_choice_made_in_the_app_counts(client, tmp_path, monkeypatch):
    file = tmp_path / "config.yaml"
    SettingsStore(file).change("live_microphone", "Desk")
    monkeypatch.setattr("characteranimator.config.CONFIG_FILE", file)
    launch.main(["listen", "microphone"])
    launch.main(["listen", "recording"])
    assert client.asked[1::2] == [("listen", "microphone", "Desk"), ("listen", "recording", None)]
    client.asked.clear()
    launch.main(["watch", "webcam"])
    launch.main(["watch", "phone"])
    assert client.asked[1::2] == [("watch", "webcam", None), ("watch", "phone", "front")]


def test_a_voice_preset_is_found_by_its_name(client, tmp_path, monkeypatch):
    monkeypatch.setattr("characteranimator.config.CONFIG_FILE", tmp_path / "config.yaml")
    launch.main(["preset", "Old", "Radio"])
    launch.main(["preset", "own 7"])
    launch.main(["preset"])
    asked = [words for words in client.asked if words[0] == "use_preset"]
    assert asked == [("use_preset", "old radio"), ("use_preset", "own 7"), ("use_preset", "normal")]


def test_the_hotkeys_do_not_start_the_character(client, monkeypatch):
    done = []
    for word in ("keys", "nokeys", "reminder"):
        monkeypatch.setitem(launch.KEY_COMMANDS, word, lambda word=word: done.append(word))
        launch.main([word])
    assert done == ["keys", "nokeys", "reminder"]
    assert not client.asked


def test_the_cameras_own_process_only_looks(client, monkeypatch):
    looked = []
    looking = SimpleNamespace(look=lambda port, key: looked.append((port, key)))
    monkeypatch.setitem(sys.modules, "characteranimator.camera.looking", looking)
    launch.main(["look", "4711", "secret"])
    assert looked == [(4711, "secret")]
    with pytest.raises(SystemExit, match="live watch webcam"):
        launch.main(["look", "here"])
    assert not client.asked


def test_quitting_does_not_start_it_first(running):
    launch.main(["quit"])
    launch.main(["quit"])
    assert running.asked == [("quit",)]


def test_an_unknown_command_is_explained(client):
    with pytest.raises(SystemExit) as end:
        launch.main(["dance"])
    assert "'dance'" in end.value.code and "move, mood" in end.value.code
    assert not client.asked


def test_a_second_start_shows_the_one_that_runs(running, monkeypatch):
    monkeypatch.setattr(launch, "_serve", lambda _who: pytest.fail("a second service"))
    launch.main([])
    launch.main(["character", "Ada", "two"])
    assert running.asked == [("show", True), ("use_character", "Ada two")]


def test_it_starts_with_the_character_that_is_wanted(client, monkeypatch):
    started = []
    monkeypatch.setattr(launch, "_serve", started.append)
    launch.main([])
    launch.main(["character", "Ada", "two"])
    assert started == [None, "Ada two"]
    assert not client.asked


def test_two_starts_at_the_same_moment_leave_one_service(client, monkeypatch):
    def too_late(_who) -> None:
        client._runs = True
        raise AppError("Another program uses port 39170")

    monkeypatch.setattr(launch, "_serve", too_late)
    launch.main([])
    assert client.asked == [("show", True)]


@pytest.mark.usefixtures("client")
def test_a_port_that_something_else_uses_is_said_plainly(monkeypatch):
    def refused(_who) -> None:
        raise AppError("Another program uses port 39170", "Close that program")

    monkeypatch.setattr(launch, "_serve", refused)
    with pytest.raises(SystemExit, match="Another program uses port 39170. Close that program"):
        launch.main([])


def test_telling_it_something_loads_no_qt_and_no_numpy():
    code = (
        "import sys, characteranimator.service.launch;"
        "print([name for name in ('PySide6', 'numpy', 'moderngl') if name in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"


def test_the_service_loads_nothing_of_the_apps_window():
    code = (
        "import sys, characteranimator.service.program;"
        "print([name for name in sys.modules"
        " if name.startswith(('characteranimator.window', 'PySide6.QtWidgets'))])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"


@ON_WINDOWS
def test_it_breaks_away_from_its_starter_when_that_is_allowed(monkeypatch):
    tried = []

    def start(command, creationflags, **_streams):
        tried.append((command, creationflags))
        if creationflags & subprocess.CREATE_BREAKAWAY_FROM_JOB:
            raise PermissionError

    monkeypatch.setattr(starting, "program_path", lambda: Path("app/CharacterAnimator.exe"))
    monkeypatch.setattr(starting.subprocess, "Popen", start)
    starting.start_live("Ada two")
    command = ["app\\CharacterAnimator.exe", "live", "character", "Ada two"]
    assert [tried_one for tried_one, _ in tried] == [command] * 2
    assert tried[1][1] == starting.ON_ITS_OWN


def test_a_program_that_windows_will_not_start_is_reported(monkeypatch):
    def refuse(*_words, **_more):
        raise OSError

    monkeypatch.setattr(starting, "program_path", lambda: Path("app/CharacterAnimator.exe"))
    monkeypatch.setattr(starting.subprocess, "Popen", refuse)
    with pytest.raises(AppError, match="could not be started"):
        starting.start_live(None)


@ON_WINDOWS
def test_a_packaged_app_starts_itself_as_a_new_program(monkeypatch):
    started = []
    monkeypatch.setattr("characteranimator.programs.program.IS_PACKAGED", True)
    monkeypatch.setattr(starting, "IS_PACKAGED", True)
    monkeypatch.setattr(
        starting.subprocess, "Popen", lambda command, **more: started.append((command, more["env"]))
    )
    starting.start_live(None)
    ((command, environment),) = started
    assert command == [sys.executable, "live"]
    assert environment["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


@pytest.mark.parametrize("words", [[], ["move", "wave"], ["follow"], ["quit"]])
def test_a_system_without_it_says_so_plainly(client, monkeypatch, words):
    monkeypatch.setattr(launch, "LIVE_IS_SUPPORTED", False)
    with pytest.raises(SystemExit, match="works only on Windows"):
        launch.main(words)
    assert not client.asked


def test_a_system_without_it_starts_nothing(monkeypatch):
    monkeypatch.setattr(starting, "LIVE_IS_SUPPORTED", False)
    monkeypatch.setattr(starting.subprocess, "Popen", lambda *_, **__: pytest.fail("started"))
    with pytest.raises(AppError, match="works only on Windows"):
        starting.start_live(None)


def test_only_windows_has_it():
    assert (sys.platform == "win32") == support.LIVE_IS_SUPPORTED
