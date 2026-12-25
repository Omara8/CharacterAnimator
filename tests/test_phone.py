"""The camera of an Android phone, with stand-ins for adb and the phone."""

import subprocess
import threading
import time
from pathlib import Path

import pytest

from characteranimator.app.errors import AppError
from characteranimator.camera import adb as adb_module
from characteranimator.camera import phone as phone_module
from characteranimator.camera.adb import PROGRAM, Adb, Phone, PhoneState, find_adb
from characteranimator.camera.phone import OUR_IDS, SOCKET, PhoneCamera

READY = Phone("SERIAL1", "My phone", PhoneState.READY, 12)
CAMERAS = """[server] INFO: List of cameras:
    --camera-id=0    (back, 4032x3024, fps={15, 30}, zoom-range=[0.6, 10])
        - 1920x1080
      High speed capture (--camera-high-speed):
        - 1280x720 (fps={120, 240})
    --camera-id=1    (front, 3648x2736, fps={15, 30})
        - 1920x1080
        - 1280x720
    --camera-id=3    (front, 3216x2208, fps={15, 30})
        - 640x480
"""


class FakeRun:
    """A server on the phone: it prints nothing and goes on until it is ended."""

    def __init__(self):
        self._ended = threading.Event()
        self._lines: list[bytes] = []
        self.stdout = self._read()

    def finish(self, *lines: bytes) -> None:
        self._lines = list(lines)
        self._ended.set()

    def kill(self) -> None:
        self._ended.set()

    def wait(self, _longest: float) -> int:
        return 0

    def _read(self):
        self._ended.wait(10)
        yield from self._lines


class FakeAdb:
    def __init__(self):
        self.found = [READY]
        self.cameras, self.listening, self.connected = CAMERAS, "1", True
        self.ports: dict[int, str] = {}
        self.commands: list[str] = []
        self.started: list[str] = []
        self.run = FakeRun()

    def phones(self) -> list[Phone]:
        return self.found

    def is_connected(self, _serial: str) -> bool:
        return self.connected

    def shell(self, _serial: str, command: str, _longest: float = 0) -> str:
        self.commands.append(command)
        if "list_camera_sizes" in command:
            return self.cameras
        return self.listening if command.startswith("grep") else ""

    def start(self, _serial: str, command: str) -> FakeRun:
        self.started.append(command)
        return self.run

    def push(self, _serial: str, _file: Path, _target: str) -> None:
        pass

    def forward(self, _serial: str, name: str) -> int:
        self.ports[40000] = name
        return 40000

    def remove_forward(self, _serial: str, port: int) -> None:
        del self.ports[port]

    def forwards(self, _serial: str) -> dict[int, str]:
        return dict(self.ports)


@pytest.fixture
def adb(monkeypatch) -> FakeAdb:
    fake = FakeAdb()
    monkeypatch.setattr(phone_module, "find_adb", lambda _folder: Path("adb"))
    monkeypatch.setattr(phone_module, "Adb", lambda _program: fake)
    monkeypatch.setattr(phone_module, "LOOK_AGAIN_SECONDS", 0.01)
    return fake


@pytest.fixture
def camera(adb, tmp_path):
    (tmp_path / "phone-camera").mkdir()
    (tmp_path / "phone-camera" / "scrcpy-server").write_bytes(b"server")
    camera = PhoneCamera(tmp_path)
    yield camera
    adb.run.kill()
    camera.close()


def wait_for(is_so) -> None:
    give_up_at = time.monotonic() + 5
    while not is_so():
        assert time.monotonic() < give_up_at
        time.sleep(0.01)


def test_opens_and_closes_without_touching_what_others_forward(adb, camera):
    adb.ports = {1: "scrcpy_12345678", 2: SOCKET + OUR_IDS + "0001"}
    assert camera.open("front") == 40000
    assert set(adb.ports) == {1, 40000}
    server_id = adb.ports[40000].removeprefix(SOCKET)
    options = adb.started[0].split()
    assert f"scid={server_id}" in options
    assert {"camera_facing=front", "camera_size=1280x720", "raw_stream=true"} <= set(options)
    assert int(server_id, 16) < 0x80000000
    assert camera.problem == ""

    camera.close()
    assert set(adb.ports) == {1}
    assert f"scid=[0]{server_id[1:]}" in adb.commands[-1]
    assert camera.problem == ""


def test_a_size_the_camera_lacks_is_not_asked_for(adb, camera):
    camera.open("back")
    assert "max_size=1280" in adb.started[0]
    assert "camera_size" not in adb.started[0]


def test_a_missing_side_is_told(adb, camera):
    adb.cameras = "    --camera-id=0    (back, 4032x3024)\n        - 1280x720\n"
    with pytest.raises(AppError, match="no front camera"):
        camera.open("front")


@pytest.mark.parametrize(
    ("found", "words"),
    [
        ([], "No phone was found"),
        ([Phone("S", "P", PhoneState.NOT_ALLOWED, None)], "does not allow this PC"),
        ([Phone("S", "P", PhoneState.OFFLINE, None)], "not connected"),
        ([Phone("S", "P", PhoneState.READY, 11)], "too old"),
    ],
)
def test_says_why_no_phone_can_be_used(adb, camera, found, words):
    adb.found = found
    with pytest.raises(AppError, match=words) as told:
        camera.open("front")
    assert told.value.fix


@pytest.mark.parametrize(
    ("line", "connected", "words"),
    [
        (b"[server] WARN: Camera disconnected\n", True, "Another app"),
        (b"[server] ERROR: Camera error: 3\n", True, "does not allow its camera"),
        (b"", True, "camera stopped"),
        (b"", False, "not connected"),
    ],
)
def test_says_why_the_camera_stopped(adb, camera, line, connected, words):
    camera.open("front")
    adb.connected = connected
    adb.run.finish(line)
    wait_for(lambda: camera.problem)
    assert words in camera.problem


def test_a_server_that_ends_at_once_is_told_and_cleaned_up(adb, camera):
    adb.listening = "0"
    adb.run.finish(b"[server] ERROR: something\n")
    with pytest.raises(AppError, match="camera stopped"):
        camera.open("front")
    assert not adb.ports


def test_closing_ends_an_opening_that_still_waits(adb, camera):
    adb.listening = "0"
    told: list[AppError] = []

    def open_it() -> None:
        try:
            camera.open("front")
        except AppError as error:
            told.append(error)

    opening = threading.Thread(target=open_it)
    opening.start()
    wait_for(lambda: adb.started)
    camera.close()
    opening.join(5)
    assert "switched off" in str(told[0])
    assert not adb.ports


class FakeProcess:
    """One call of adb, answered from `ANSWERS` by the first word that fits."""

    ANSWERS = {
        "devices": b"* daemon started successfully\nList of devices attached\n"
        b"emulator-5554 device product:sdk model:sdk_phone\n"
        b"10.0.0.2:5555 device model:Far_One\n"
        b"AAA unauthorized usb:1-1\n"
        b"BBB offline\n"
        b"CCC device product:phone model:PHONE_1\n\n",
        "shell": b"12\nmaker\nPHONE-1\nMy phone\n",
    }
    calls: list[tuple[list[str], dict]] = []

    def __init__(self, command: list[str], **how):
        self.calls.append((command[1:], how))
        self.returncode = 0
        self._answer = next((self.ANSWERS[word] for word in command if word in self.ANSWERS), b"")

    def wait(self, _longest: float) -> int:
        return 0

    def communicate(self, timeout: float) -> tuple[bytes, None]:
        assert timeout
        return self._answer, None


def test_lists_real_phones_and_starts_the_helper_without_pipes(monkeypatch):
    monkeypatch.setattr(FakeProcess, "calls", [])
    monkeypatch.setattr(adb_module.subprocess, "Popen", FakeProcess)
    phones = Adb(Path("tools/adb")).phones()
    assert [(phone.serial, phone.state, phone.android) for phone in phones] == [
        ("AAA", PhoneState.NOT_ALLOWED, None),
        ("BBB", PhoneState.OFFLINE, None),
        ("CCC", PhoneState.READY, 12),
        ("10.0.0.2:5555", PhoneState.READY, 12),
    ]
    assert phones[2].name == "My phone"
    words, how = FakeProcess.calls[0]
    assert words == ["start-server"]
    assert how["stdout"] == how["stderr"] == subprocess.DEVNULL


def test_the_adb_of_this_pc_comes_before_the_downloaded_one(monkeypatch, tmp_path):
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT", "LOCALAPPDATA"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(adb_module.shutil, "which", lambda _name: None)
    assert find_adb(tmp_path) is None
    downloaded = tmp_path / "adb" / PROGRAM
    own = tmp_path / "kit" / "platform-tools" / PROGRAM
    for program in (downloaded, own):
        program.parent.mkdir(parents=True)
        program.touch()
    assert find_adb(tmp_path) == downloaded
    monkeypatch.setenv("ANDROID_HOME", str(tmp_path / "kit"))
    assert find_adb(tmp_path) == own
