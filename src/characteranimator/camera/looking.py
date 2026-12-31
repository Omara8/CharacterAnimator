"""The process that watches the camera: pictures in, messages about the person out."""

import ctypes
import os
import socket
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes

import numpy as np

from characteranimator.app.errors import AppError
from characteranimator.camera.body_tracker import BodyTracker
from characteranimator.camera.line import (
    HOST,
    KEY,
    PROBLEM,
    Line,
    Orders,
    body_message,
    picture_message,
    seen_message,
)
from characteranimator.camera.pictures import Pictures, Shot, turned
from characteranimator.camera.seen import BodySeen
from characteranimator.camera.tracker import Tracker, Upright

ANSWERS_WITHIN_S = 10
PATIENCE_S = 0.5
NO_PICTURE_S = 5  # without a picture before that is told
GIVE_UP_S = 10  # without a picture before the camera counts as lost
AGAIN_AFTER_S = 2
BETWEEN_PICTURES_S = 0.03  # at least; 30 pictures a second just fit
BETWEEN_SEARCHES_S = 0.1
BETWEEN_SMALL_PICTURES_S = 0.2


def look(port: int, key: str) -> None:
    """Runs until the live service hangs up, or a phone is lost.

    `key` proves that the service started it.
    """
    _give_words_a_place()
    _take_everything_down_at_the_end()
    line = Line(socket.create_connection((HOST, port), ANSWERS_WITHIN_S))
    line.send({KEY: key})
    message = line.receive()
    if message is None:
        return
    line.be_patient_for(None)
    threading.Thread(target=_end_with, args=(line,), daemon=True).start()
    try:
        _follow_orders(line, Orders.read(message))
    except OSError:
        return  # the service is gone


def _follow_orders(line: Line, orders: Orders) -> None:
    try:
        tracker = Tracker(orders.helper, orders.model)
        bodies = BodyTracker(orders.body_model, orders.hand_model)
    except Exception as error:
        fix = "Get it again in Settings, under Models"
        line.send({PROBLEM: f"Camera tracking does not start: {error}. {fix}"})
        threading.Event().wait()  # trying again would change nothing
        return
    Looker(line, orders, Upright(tracker.find), bodies.find).run()


class Looker:
    """Keeps a camera open. A webcam that is lost is opened again."""

    def __init__(
        self,
        line: Line,
        orders: Orders,
        upright: Upright,
        find_body: Callable[[np.ndarray, float], BodySeen | None],
    ):
        self._line, self._orders, self._upright = line, orders, upright
        self._find_body = find_body
        self._beside = ThreadPoolExecutor(1)
        self._told: str | None = None
        self._next_small = 0.0

    def run(self) -> None:
        self.watch_once()
        while self._orders.camera.can_reopen:
            time.sleep(AGAIN_AFTER_S)
            self.watch_once()

    def watch_once(self) -> None:
        """Until the camera is lost. Its modes are tried until one gives pictures."""
        for mode in self._orders.camera.modes:
            try:
                pictures = Pictures(self._orders.ffmpeg, self._orders.camera, mode)
            except AppError as error:
                self._tell(f"{error}. {error.fix}")
                return
            try:
                had_pictures = self._follow(pictures)
            finally:
                pictures.close()
            if had_pictures or not pictures.refused_mode:
                break
        self._tell(pictures.problem)

    def _follow(self, pictures: Pictures) -> bool:
        """Until there are no more. Says whether there were any."""
        had_pictures, last = False, time.monotonic()
        while True:
            shot = pictures.next(PATIENCE_S)
            now = time.monotonic()
            if shot is None:
                if pictures.has_ended or now - last > GIVE_UP_S:
                    return had_pictures
                if now - last > NO_PICTURE_S:
                    self._tell(pictures.problem)
                continue
            had_pictures, last = True, now
            self._tell("")
            self._look_at(shot)
            if now >= self._next_small:
                self._next_small = now + BETWEEN_SMALL_PICTURES_S
                small = pictures.small_jpeg(shot, self._upright.quarters)
                self._line.send(picture_message(small))
            least = BETWEEN_SEARCHES_S if self._upright.is_searching else BETWEEN_PICTURES_S
            time.sleep(max(0.0, now + least - time.monotonic()))

    def _look_at(self, shot: Shot) -> None:
        """Finds the face and the body at the same time, to be done before the next picture."""
        upright = turned(shot.pixels, self._upright.quarters)
        finding = self._beside.submit(self._find_body, upright, shot.at)
        if face := self._upright.look(shot.pixels, shot.at):
            self._line.send(seen_message(face))
        if body := finding.result():
            self._line.send(body_message(body))

    def _tell(self, problem: str) -> None:
        if problem != self._told:
            self._told = problem
            self._line.send({PROBLEM: problem})


def _end_with(line: Line) -> None:
    """Ends this process at once when the service hangs up, whatever else it is doing."""
    try:
        for _ in line.messages():
            pass
    except (OSError, ValueError):
        pass
    finally:
        os._exit(0)


def _give_words_a_place() -> None:
    """A program without a console has no streams, and some libraries write to them."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("per_process_time", ctypes.c_int64),
        ("per_job_time", ctypes.c_int64),
        ("flags", wintypes.DWORD),
        ("least_working_set", ctypes.c_size_t),
        ("most_working_set", ctypes.c_size_t),
        ("most_processes", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD),
        ("scheduling", wintypes.DWORD),
    ]


class _Limits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits),
        ("input_and_output", ctypes.c_uint64 * 6),
        ("memory", ctypes.c_size_t * 4),
    ]


EXTENDED_LIMITS, KILL_ON_CLOSE = 9, 0x2000


def _take_everything_down_at_the_end() -> None:
    """Windows ends FFmpeg together with this process, even when this process is killed.

    Both are in a job that ends when its last handle closes. This process has the only one and
    never closes it.
    """
    if sys.platform != "win32":
        return
    windows = ctypes.WinDLL("kernel32")
    windows.CreateJobObjectW.restype = wintypes.HANDLE
    windows.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    windows.GetCurrentProcess.restype = wintypes.HANDLE
    windows.SetInformationJobObject.argtypes = (
        *(wintypes.HANDLE, ctypes.c_int),
        *(ctypes.c_void_p, wintypes.DWORD),
    )
    windows.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    job = windows.CreateJobObjectW(None, None)
    limits = _Limits(basic=_BasicLimits(flags=KILL_ON_CLOSE))
    windows.SetInformationJobObject(
        job, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
    )
    windows.AssignProcessToJobObject(job, windows.GetCurrentProcess())
