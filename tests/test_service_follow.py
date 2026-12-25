"""The eye of the character's source in Streamlabs, with a stand-in for Streamlabs."""

import json
import subprocess
import sys
import threading

import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.service import usual_microphone
from characteranimator.service.client import SENDER
from characteranimator.service.follow import follow_while_open
from characteranimator.service.streamlabs import Streamlabs, StreamlabsGone

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Streamlabs Desktop on Windows")


class FakeClient:
    def __init__(self):
        self.asked, self.refuses = [], False

    def is_running(self) -> bool:
        return "start" in self.asked

    def start(self) -> None:
        self.asked.append("start")
        if self.refuses:
            raise AppError("It did not start")

    def show(self, _shown: bool) -> None:
        self.asked.append("show")

    def quit(self) -> None:
        self.asked.append("quit")


class FakeStreamlabs:
    """Gives one answer after another, then is closed."""

    def __init__(self, *answers):
        self._answers = list(answers)

    def shows_the_character(self) -> bool | None:
        return self._answers.pop(0)

    def wait_for_change(self) -> None:
        if not self._answers:
            raise StreamlabsGone

    def close(self) -> None:
        self._answers.clear()


@pytest.mark.parametrize(
    ("eyes", "asked"),
    [
        ([True, False, True, False], ["start", "show", "quit", "start", "show", "quit"]),
        ([True, True], ["start", "show", "quit"]),  # closing Streamlabs switches it off
        ([False], []),
        ([None, None], []),  # it has no source there, so it is left alone
    ],
)
def test_the_eye_switches_the_character(eyes, asked):
    client = FakeClient()
    follow_while_open(client, lambda: FakeStreamlabs(*eyes))
    assert client.asked == asked


def test_a_start_that_fails_does_not_end_the_following():
    client = FakeClient()
    client.refuses = True
    follow_while_open(client, lambda: FakeStreamlabs(True, False, True))
    assert client.asked.count("start") == 2


def test_streamlabs_that_is_closed_is_waited_for():
    def closed():
        raise StreamlabsGone

    client = FakeClient()
    follow_while_open(client, closed)
    assert client.asked == []


ITEM = {"id": "one", "sourceId": "ours", "visible": True}
ANSWERS = {
    "getSources": [
        {"sourceId": "ours", "type": "spout_capture"},
        {"sourceId": "game", "type": "game_capture"},
    ],
    "getSettings": {"spoutsenders": SENDER},
    "getScenes": [{"nodes": [ITEM, {"id": "folder", "sceneNodeType": "folder"}]}],
}


@pytest.fixture
def channel():
    """The other end of a real pipe, and the `Streamlabs` that is connected to it."""
    from multiprocessing.connection import PipeListener

    name = rf"\\.\pipe\characteranimator-test-{threading.get_ident()}"
    listener = PipeListener(name)
    ends = {}

    def serve() -> None:
        line = ends["line"] = listener.accept()
        unread = b""
        while True:
            try:
                unread += _read(line)
            except (EOFError, OSError):
                return
            while b"\n" in unread:
                question, unread = unread.split(b"\n", 1)
                asked = json.loads(question)
                _say(line, id=asked["id"], result=ANSWERS.get(asked["method"], {}))

    threading.Thread(target=serve, daemon=True).start()
    streamlabs = Streamlabs(name)
    yield streamlabs, ends["line"]
    streamlabs.close()
    listener.close()


def _read(line) -> bytes:
    import _winapi

    data, _error = _winapi.ReadFile(line.fileno(), 1, True)
    data.GetOverlappedResult(True)
    return data.getbuffer()


def _say(line, **message) -> None:
    import _winapi

    sent, _error = _winapi.WriteFile(line.fileno(), json.dumps(message).encode() + b"\n", True)
    sent.GetOverlappedResult(True)


def _tell(line, item) -> None:
    _say(line, id=None, result={"_type": "EVENT", "data": item})


def test_only_the_eye_counts_not_a_move(channel):
    streamlabs, line = channel
    assert streamlabs.shows_the_character() is True
    changed = threading.Event()

    def wait() -> None:
        streamlabs.wait_for_change()
        changed.set()

    threading.Thread(target=wait, daemon=True).start()
    _tell(line, ITEM | {"transform": {"position": {"x": 5}}})
    assert not changed.wait(0.3)
    _tell(line, ITEM | {"visible": False})
    assert changed.wait(5)


def test_the_microphone_is_the_mic_aux_input(channel, monkeypatch):
    sources = [
        {"sourceId": "sound", "type": "wasapi_output_capture", "channel": 1},
        {"sourceId": "ours", "type": "spout_capture"},
        {"sourceId": "voice", "type": "wasapi_input_capture", "channel": 3},
    ]
    monkeypatch.setitem(ANSWERS, "getSources", sources)
    monkeypatch.setitem(ANSWERS, "getSettings", {"device_id": "{0.0.1}.{desk}"})
    assert channel[0].microphone() == "{0.0.1}.{desk}"
    monkeypatch.setitem(ANSWERS, "getSources", sources[:2])
    assert channel[0].microphone() is None


@pytest.mark.parametrize(
    ("in_streamlabs", "used"),
    [
        ("default", None),
        ("desk id", "Desk"),
        ("unplugged id", "Chosen in the app"),
        (StreamlabsGone, "Chosen in the app"),
    ],
)
def test_streamlabs_decides_the_microphone_while_it_is_open(
    monkeypatch, tmp_path, in_streamlabs, used
):
    class Open(FakeStreamlabs):
        def microphone(self) -> str:
            if in_streamlabs is StreamlabsGone:
                raise StreamlabsGone
            return in_streamlabs

    settings = SettingsStore(tmp_path / "config.yaml")
    settings.change("live_microphone", "Chosen in the app")
    monkeypatch.setattr(usual_microphone, "Streamlabs", Open)
    monkeypatch.setattr(usual_microphone, "microphones_by_id", lambda: {"desk id": "Desk"})
    assert usual_microphone.usual_microphone(settings) == used


def test_waiting_loads_no_qt_and_no_numpy():
    code = (
        "import sys, characteranimator.service.follow;"
        "print([name for name in ('PySide6', 'numpy', 'moderngl') if name in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"
