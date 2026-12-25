"""The camera of an Android phone on USB, through the part of scrcpy that runs on the phone."""

import re
import secrets
import subprocess
import time
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from threading import Lock, Thread

from characteranimator.app.errors import AppError
from characteranimator.camera.adb import Adb, Phone, PhoneState, find_adb

FIRST_ANDROID = 12
SERVER_VERSION = "5.2"
ON_PHONE = "/data/local/tmp/characteranimator-camera.jar"
SERVER = f"CLASSPATH={ON_PHONE} app_process / com.genymobile.scrcpy.Server {SERVER_VERSION}"
SOCKET = "scrcpy_"  # the server adds its id
OUR_IDS = "0ca5"  # how the ids of this app's servers start, to know them from other ones
SIZE = "1280x720"
LONGEST_SIDE = 1280
LIST_SECONDS = 15.0
LISTEN_SECONDS = 15.0
LOOK_AGAIN_SECONDS = 0.2
SURELY_LISTENING_SECONDS = 2.0  # after its first words, where the phone hides its sockets
CAMERA = re.compile(r"--camera-id=\S+\s+\((\w+),")
CAMERA_SIZE = re.compile(r"\s+- (\d+x\d+)\s*")

TAKEN = ("in use", "in_use", "camera disconnected", "camera error: 1", "camera error: 2")
FORBIDDEN = ("camera_disabled", "is disabled", "access denied", "camera error: 3")


class PhoneCamera:
    """The stream is for one reader. When that one leaves, the server on the phone ends, and the
    camera has to be opened again."""

    def __init__(self, ai_folder: Path):
        self._ai_folder = ai_folder
        self._state = Lock()  # for the two below
        self._wish: object | None = None  # the newest call of `open`, None after `close`
        self._server: _Server | None = None
        self._opening = Lock()

    def open(self, side: str) -> int:
        """Blocks for some seconds. Returns the port on this PC that gives the camera as h264.
        A `close` or another `open` meanwhile makes it give up with an AppError."""
        wish = object()
        with self._state:
            self._wish = wish
        with self._opening:
            self._end_server()
            self._go_on(wish)
            return self._open(side, wish)

    def close(self) -> None:
        """Ends the server on the phone. May block for a moment."""
        with self._state:
            self._wish = None
        self._end_server()

    @property
    def problem(self) -> str:
        """Why the camera stopped by itself. Empty when all is well."""
        with self._state:
            server = self._server
        return server.why_ended if server else ""

    def _open(self, side: str, wish: object) -> int:
        program = find_adb(self._ai_folder)
        if program is None:
            raise AppError("The link to Android phones is missing", "Get “Android link (adb)”")
        helper = self._ai_folder / "phone-camera" / "scrcpy-server"
        if not helper.is_file():
            raise AppError("The phone camera part is missing", "Get “Phone camera (scrcpy)”")
        adb = Adb(program)
        serial = _choose(adb.phones()).serial
        self._go_on(wish)
        _end_leftovers(adb, serial)
        adb.push(serial, helper, ON_PHONE)
        self._go_on(wish)
        size = _size_option(_camera_sizes(adb, serial), side)
        self._go_on(wish)
        server = _Server(adb, serial, side, size)
        with self._state:
            is_wanted = self._wish is wish
            if is_wanted:
                self._server = server
        try:
            self._go_on(wish)
            server.wait_until_listening(lambda: self._go_on(wish))
        except AppError:
            if is_wanted:
                self._end_server()
            else:
                server.end()
            raise
        return server.port

    def _go_on(self, wish: object) -> None:
        with self._state:
            if self._wish is not wish:
                raise AppError("The phone's camera was switched off")

    def _end_server(self) -> None:
        with self._state:
            server, self._server = self._server, None
        if server is not None:
            server.end()


class _Server:
    """One run of the server on the phone."""

    def __init__(self, adb: Adb, serial: str, side: str, size: str):
        self._adb, self._serial = adb, serial
        self._id = OUR_IDS + secrets.token_hex(2)
        self._printed: deque[str] = deque(maxlen=80)
        self._failure: AppError | None = None
        self.port = adb.forward(serial, SOCKET + self._id)
        try:
            self._process = adb.start(serial, _command(self._id, side, size))
        except AppError:
            with suppress(AppError):
                adb.remove_forward(serial, self.port)
            raise
        self._reader = Thread(target=self._read, args=(self._process,), daemon=True)
        self._reader.start()

    @property
    def why_ended(self) -> str:
        failure = self._failure
        return f"{failure}. {failure.fix}" if failure else ""

    def wait_until_listening(self, check_stop: Callable[[], None]) -> None:
        """The port must not be tried out, because the server serves only its first visitor."""
        started = time.monotonic()
        spoke_at = None
        while time.monotonic() < started + LISTEN_SECONDS:
            check_stop()
            if self._failure:
                raise self._failure
            if spoke_at is None and self._printed:
                spoke_at = time.monotonic()
            count = self._adb.shell(
                self._serial, f"grep -c {SOCKET}{self._id} /proc/net/unix"
            ).strip()
            if count.isdigit():
                if int(count):
                    return
            elif spoke_at and time.monotonic() > spoke_at + SURELY_LISTENING_SECONDS:
                return
            time.sleep(LOOK_AGAIN_SECONDS)
        raise AppError(
            "The phone's camera did not start", "Unlock the phone, plug it in again and try again"
        )

    def end(self) -> None:
        with suppress(AppError):
            self._adb.shell(self._serial, f"{_kill(self._id)}; rm -f {ON_PHONE}")
        with suppress(AppError):
            self._adb.remove_forward(self._serial, self.port)
        self._process.kill()
        with suppress(subprocess.TimeoutExpired):
            self._process.wait(1)

    def _read(self, process: subprocess.Popen[bytes]) -> None:
        for line in process.stdout:
            self._printed.append(line.decode("utf-8", "replace"))
        try:
            is_connected = self._adb.is_connected(self._serial)
        except AppError:
            is_connected = False
        self._failure = _reason("".join(self._printed)) if is_connected else _unplugged()


def _choose(phones: list[Phone]) -> Phone:
    for phone in phones:
        if phone.state is PhoneState.READY and (phone.android or 0) >= FIRST_ANDROID:
            return phone
    states = {phone.state for phone in phones}
    if PhoneState.NOT_ALLOWED in states:
        raise AppError(
            "The phone does not allow this PC yet",
            "Unlock the phone and accept the question about USB debugging",
        )
    if PhoneState.READY in states:
        raise AppError(
            f"The phone's Android is too old: its camera needs Android {FIRST_ANDROID} or newer",
            "Update the phone, or use another phone or a webcam",
        )
    if PhoneState.OFFLINE in states:
        raise _unplugged()
    raise AppError(
        "No phone was found",
        "Plug it in with a cable that can carry data, and switch on USB debugging on the phone",
    )


def _command(server_id: str, side: str, size: str) -> str:
    options = (
        f"scid={server_id}",
        "log_level=info",
        "tunnel_forward=true",
        "audio=false",
        "control=false",
        "cleanup=false",
        "raw_stream=true",
        "video_source=camera",
        f"camera_facing={side}",
        size,
        "camera_fps=30",
        "max_fps=30",
        "video_bit_rate=4000000",
    )
    return " ".join((SERVER, *options))


def _camera_sizes(adb: Adb, serial: str) -> dict[str, set[str]]:
    """The picture sizes of the first camera on each side, which is the one the server takes."""
    text = adb.shell(serial, f"{SERVER} list_camera_sizes=true cleanup=false", LIST_SECONDS)
    cameras: dict[str, set[str]] = {}
    sizes: set[str] = set()
    for line in text.splitlines():
        if camera := CAMERA.search(line):
            sizes = set()
            cameras.setdefault(camera[1], sizes)
        elif size := CAMERA_SIZE.fullmatch(line):
            sizes.add(size[1])
    return cameras


def _size_option(cameras: dict[str, set[str]], side: str) -> str:
    """A size the camera does not have would fail only once the stream is being read."""
    if cameras and side not in cameras:
        raise AppError(f"The phone has no {side} camera", "Choose the other side")
    if SIZE in cameras.get(side, ()):
        return f"camera_size={SIZE}"
    return f"max_size={LONGEST_SIDE}"


def _end_leftovers(adb: Adb, serial: str) -> None:
    """A server of this app that outlived a crash would keep the camera."""
    adb.shell(serial, _kill(OUR_IDS))
    for port, name in adb.forwards(serial).items():
        if name.startswith(SOCKET + OUR_IDS):
            adb.remove_forward(serial, port)


def _kill(server_id: str) -> str:
    """The brackets keep the pattern from matching the shell that runs this very command."""
    return f"pkill -f 'scid=[{server_id[0]}]{server_id[1:]}'"


def _reason(printed: str) -> AppError:
    said = printed.lower()
    if any(word in said for word in TAKEN):
        return AppError(
            "Another app on the phone uses the camera",
            "Close camera apps and video calls on the phone",
        )
    if any(word in said for word in FORBIDDEN):
        return AppError(
            "The phone does not allow its camera now",
            "Unlock the phone and switch on “Camera access” in its quick settings",
        )
    return AppError("The phone's camera stopped", "Unlock the phone and try again")


def _unplugged() -> AppError:
    return AppError("The phone is not connected", "Plug the cable in again and unlock the phone")
