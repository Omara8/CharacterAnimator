"""Watches a camera in a process of its own, and keeps the newest thing it saw."""

import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
from contextlib import suppress
from pathlib import Path

from characteranimator.ai_folder import HELPER
from characteranimator.app.errors import AppError
from characteranimator.camera.line import (
    BODY,
    HOST,
    KEY,
    PICTURE,
    PROBLEM,
    SEEN,
    Line,
    Orders,
    read_picture,
)
from characteranimator.camera.pictures import Camera
from characteranimator.camera.seen import BodySeen, FaceSeen
from characteranimator.core.processes import NEW_START, NO_WINDOW
from characteranimator.places import IS_PACKAGED
from characteranimator.programs import program_path

FOLDER, MODEL = "mediapipe-face", "face_landmarker.task"
BODY_MODEL, HAND_MODEL = "pose_landmarker_lite.task", "hand_landmarker.task"
GONE_S = 0.4
COMES_UP_WITHIN_S = 30
PROVES_ITSELF_WITHIN_S = 2
ENDS_WITHIN_S = 3
AGAIN_AFTER_S = 5
LOOKS_FOR_A_STOP_S = 0.25
STOPPED = "Following your face stopped"
BELOW_NORMAL = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)  # FFmpeg gets it too


class Watcher:
    """Nothing here waits for the camera."""

    def __init__(self, ai_folder: Path, ffmpeg: Path):
        self._folder = ai_folder / FOLDER
        self._ffmpeg = ffmpeg
        self._session: _Session | None = None

    def start(self, camera: Camera) -> None:
        """Ends what was watched before. Raises AppError when a part is missing.

        A lost phone stays lost, with a `problem`, until this is called with a new port.
        """
        self.stop()
        models = [self._folder / name for name in (MODEL, BODY_MODEL, HAND_MODEL)]
        orders = Orders(camera, self._find_ffmpeg(), self._folder / HELPER, *models)
        if not orders.helper.is_dir() or not all(model.is_file() for model in models):
            raise AppError("Camera tracking is not installed", "Get it in Settings, under Models")
        self._session = _Session(orders)

    def stop(self) -> None:
        session, self._session = self._session, None
        if session:
            session.stop()

    @property
    def seen(self) -> FaceSeen | None:
        """None when there was no face for a moment."""
        return _if_new(self._session.seen if self._session else None)

    @property
    def body(self) -> BodySeen | None:
        """None when there was no body for a moment."""
        return _if_new(self._session.body if self._session else None)

    @property
    def picture(self) -> bytes | None:
        """The newest small JPEG, turned upright."""
        session = self._session
        return session.picture if session else None

    @property
    def problem(self) -> str:
        """In plain words, and empty when all is well."""
        session = self._session
        return session.problem if session else ""

    def _find_ffmpeg(self) -> Path:
        found = shutil.which(self._ffmpeg)
        if found is None:
            raise AppError("FFmpeg was not found", "Get it in Settings, under Models")
        return Path(found)


class _Session:
    """One camera, from its start to its stop. For a webcam, a process that breaks is replaced."""

    def __init__(self, orders: Orders):
        self.seen: FaceSeen | None = None
        self.body: BodySeen | None = None
        self.picture: bytes | None = None
        self.problem = ""
        self._orders = orders
        self._stopped = threading.Event()
        self._line: Line | None = None
        self._door = socket.create_server((HOST, 0))
        self._door.settimeout(LOOKS_FOR_A_STOP_S)
        self._key = secrets.token_hex()
        try:
            process = self._start_process()
        except AppError:
            self._door.close()
            raise
        threading.Thread(target=self._run, args=(process,), daemon=True).start()

    def stop(self) -> None:
        self._stopped.set()
        if line := self._line:
            line.hang_up()

    def _run(self, process: subprocess.Popen) -> None:
        with self._door:
            self._serve(process)
            while self._orders.camera.can_reopen and not self._stopped.wait(AGAIN_AFTER_S):
                try:
                    process = self._start_process()
                except AppError as error:
                    self.problem = f"{error}. {error.fix}"
                else:
                    self._serve(process)

    def _start_process(self) -> subprocess.Popen:
        return start_looking(self._door.getsockname()[1], self._key)

    def _serve(self, process: subprocess.Popen) -> None:
        """Until the process ends, or `stop` is called."""
        if line := self._let_in(process):
            self._line = line
            try:
                self._take_messages(line)
            except (OSError, ValueError, KeyError, TypeError):
                pass  # it broke off, or sent nonsense: both end it
            finally:
                self._line = None
                line.close()
        self.seen = self.body = self.picture = None
        self.problem = self.problem or STOPPED
        _see_off(process)

    def _let_in(self, process: subprocess.Popen) -> Line | None:
        """Waits for our own process. Any other program that knocks is sent away."""
        end = time.monotonic() + COMES_UP_WITHIN_S
        while time.monotonic() < end and not self._stopped.is_set() and process.poll() is None:
            with suppress(TimeoutError):
                connection, _ = self._door.accept()
                line = Line(connection)
                line.be_patient_for(PROVES_ITSELF_WITHIN_S)
                if self._is_ours(line):
                    line.be_patient_for(None)
                    return line
                line.close()
        return None

    def _is_ours(self, line: Line) -> bool:
        try:
            key = (line.receive() or {}).get(KEY)
        except (OSError, ValueError):
            return False
        return isinstance(key, str) and secrets.compare_digest(key.encode(), self._key.encode())

    def _take_messages(self, line: Line) -> None:
        if self._stopped.is_set():  # `stop` may have come before there was a line to hang up
            return
        line.send(self._orders.message())
        for message in line.messages():
            if SEEN in message:
                self.seen = FaceSeen(**message[SEEN])
            elif BODY in message:
                self.body = BodySeen(**message[BODY])
            elif PICTURE in message:
                self.picture = read_picture(message)
            elif PROBLEM in message:
                self.problem = message[PROBLEM]
                if self.problem:
                    self.picture = None


def _if_new[Seen: (FaceSeen, BodySeen)](seen: Seen | None) -> Seen | None:
    return seen if seen and time.monotonic() - seen.at <= GONE_S else None


def start_looking(port: int, key: str) -> subprocess.Popen:
    """Starts `CharacterAnimator live look ...`, packaged or not."""
    program = program_path()
    one_thread = {"OPENBLAS_NUM_THREADS": "1"}  # its sums are small; more threads only cost
    try:
        return subprocess.Popen(
            [str(program), "live", "look", str(port), key],
            creationflags=NO_WINDOW | BELOW_NORMAL,
            env=os.environ | one_thread | (NEW_START if IS_PACKAGED else {}),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise AppError(
            f"{program} could not be started", "Install CharacterAnimator again"
        ) from error


def _see_off(process: subprocess.Popen) -> None:
    """The process ends by itself when the connection is gone. One that hangs is ended."""
    try:
        process.wait(ENDS_WITHIN_S)
    except subprocess.TimeoutExpired:
        process.kill()
