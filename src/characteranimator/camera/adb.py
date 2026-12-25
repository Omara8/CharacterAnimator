"""Talks to Android phones on USB through adb, Google's own program for that."""

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.core.processes import NO_WINDOW

PROGRAM = "adb.exe" if sys.platform == "win32" else "adb"
TOOLS = "platform-tools"  # the folder of adb in Android's development kit
START_SECONDS = 20.0
ANSWER_SECONDS = 8.0
PUSH_SECONDS = 30.0
ANDROID_STUDIO_PHONE = "emulator-"  # how the serials of simulated phones start
WAITING_FOR_YES = ("unauthorized", "authorizing")
ABOUT = (
    "getprop ro.build.version.release; getprop ro.product.manufacturer; "
    "getprop ro.product.model; settings get global device_name"
)


class PhoneState(Enum):
    READY = "ready"
    NOT_ALLOWED = "not allowed"  # the question on the phone is not accepted yet
    OFFLINE = "offline"


@dataclass(frozen=True)
class Phone:
    serial: str
    name: str
    state: PhoneState
    android: int | None  # only known when it is ready


def find_adb(ai_folder: Path) -> Path | None:
    """The adb this PC already has, else the downloaded one."""
    places = [
        Path(kit) / TOOLS / PROGRAM
        for kit in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"))
        if kit
    ]
    if local := os.environ.get("LOCALAPPDATA"):
        places.append(Path(local) / "Android" / "Sdk" / TOOLS / PROGRAM)
    if on_path := shutil.which("adb"):
        places.append(Path(on_path))
    places.append(ai_folder / "adb" / PROGRAM)
    return next((place for place in places if place.is_file()), None)


class Adb:
    """Every call blocks for a moment. No error text holds the serial of a phone."""

    def __init__(self, program: Path):
        self._program = program
        self._known: dict[str, tuple[str, int]] = {}  # serial -> name and Android version

    def phones(self) -> list[Phone]:
        """The phones on this PC, those on a cable first. Simulated phones are left out."""
        self._start_helper()
        code, text = self._run("devices", "-l")
        if code:
            raise _no_answer()
        rows = [line.split() for line in text.splitlines() if not line.startswith(("*", "List of"))]
        found = [
            self._phone(row)
            for row in rows
            if len(row) > 1 and not row[0].startswith(ANDROID_STUDIO_PHONE)
        ]
        return sorted(found, key=lambda phone: ":" in phone.serial)

    def is_connected(self, serial: str) -> bool:
        code, text = self._run("-s", serial, "get-state")
        return code == 0 and text.split()[-1:] == ["device"]

    def shell(self, serial: str, command: str, longest: float = ANSWER_SECONDS) -> str:
        """What a command on the phone printed, also when it failed."""
        return self._run("-s", serial, "shell", "-n", command, longest=longest)[1]

    def start(self, serial: str, command: str) -> subprocess.Popen[bytes]:
        """A command on the phone that goes on. All it prints comes out of `stdout`."""
        return self._open("-s", serial, "shell", "-n", command)

    def push(self, serial: str, file: Path, target: str) -> None:
        if self._run("-s", serial, "push", str(file), target, longest=PUSH_SECONDS)[0]:
            raise AppError(
                "The camera helper could not be copied to the phone",
                "Check that the phone has free space, plug it in again and try again",
            )

    def forward(self, serial: str, name: str) -> int:
        """Opens a port on this PC that leads to a named socket on the phone."""
        code, text = self._run("-s", serial, "forward", "tcp:0", f"localabstract:{name}")
        words = text.split()
        if code or not words or not words[-1].isdigit():
            raise _no_answer()
        return int(words[-1])

    def remove_forward(self, serial: str, port: int) -> None:
        self._run("-s", serial, "forward", "--remove", f"tcp:{port}")

    def forwards(self, serial: str) -> dict[int, str]:
        """The ports of this PC that lead to this phone, with the names of their sockets."""
        rows = [line.split() for line in self._run("forward", "--list")[1].splitlines()]
        return {
            int(row[1].removeprefix("tcp:")): row[2].removeprefix("localabstract:")
            for row in rows
            if len(row) == 3 and row[0] == serial and re.fullmatch(r"tcp:\d+", row[1])
        }

    def _phone(self, row: list[str]) -> Phone:
        serial, state = row[:2]
        model = next((word[6:] for word in row if word.startswith("model:")), "")
        name = model.replace("_", " ") or "Android phone"
        if state in WAITING_FOR_YES:
            return Phone(serial, name, PhoneState.NOT_ALLOWED, None)
        about = self._about(serial) if state == "device" else None
        if about is None:
            return Phone(serial, name, PhoneState.OFFLINE, None)
        return Phone(serial, about[0] or name, PhoneState.READY, about[1])

    def _about(self, serial: str) -> tuple[str, int] | None:
        """The name and the Android version. None while the phone does not tell."""
        if serial not in self._known:
            try:
                lines = [line.strip() for line in self.shell(serial, ABOUT).splitlines()]
            except AppError:
                return None
            version = re.match(r"\d+", lines[0]) if lines else None
            if version is None or len(lines) < 3:
                return None
            own_name = lines[3] if len(lines) == 4 and lines[3] != "null" else ""
            self._known[serial] = own_name or f"{lines[1]} {lines[2]}".strip(), int(version[0])
        return self._known[serial]

    def _start_helper(self) -> None:
        """adb leaves a helper running that would keep pipes of its starter open, so this call,
        which starts the helper when there is none, gets no pipes."""
        process = self._open("start-server", output=subprocess.DEVNULL)
        try:
            code = process.wait(START_SECONDS)
        except subprocess.TimeoutExpired as error:
            process.kill()
            raise _no_answer() from error
        if code:
            raise _no_answer()

    def _run(self, *words: str, longest: float = ANSWER_SECONDS) -> tuple[int, str]:
        process = self._open(*words)
        try:
            printed, _ = process.communicate(timeout=longest)
        except subprocess.TimeoutExpired as error:
            # Reading on after this could wait for ever: a helper may hold the other end.
            process.kill()
            raise _no_answer() from error
        return process.returncode, printed.decode("utf-8", "replace")

    def _open(self, *words: str, output: int = subprocess.PIPE) -> subprocess.Popen[bytes]:
        try:
            return subprocess.Popen(
                [str(self._program), *words],
                cwd=self._program.parent,  # the helper keeps this folder in use
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.DEVNULL if output == subprocess.DEVNULL else subprocess.STDOUT,
                creationflags=NO_WINDOW,
            )
        except OSError as error:
            raise AppError(
                "The link to Android phones could not be started",
                "Get “Android link (adb)” again",
            ) from error


def _no_answer() -> AppError:
    return AppError(
        "The phone does not answer", "Unlock it, take the cable out, plug it in again and try again"
    )
