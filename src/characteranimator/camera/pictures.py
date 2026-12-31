"""Gets the pictures of a webcam or a phone through FFmpeg, always the newest one."""

import io
import re
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

from characteranimator.app.errors import AppError
from characteranimator.core.processes import NO_WINDOW

SIDE = 1280  # pixels; every picture is made to fit in a square of this size
PICTURE_BYTES = SIDE * SIDE * 3
SMALL_SIDE = 320
JPEG_QUALITY = 70
KEPT_WORDS = 40  # lines
ENDS_WITHIN_S = 2

# What to ask of a webcam, in this order: not every one can do every size.
WEBCAM_MODES: tuple[tuple[str, ...], ...] = (
    ("-video_size", "1280x720", "-framerate", "30"),
    ("-video_size", "640x480", "-framerate", "30"),
    (),
)
PHONE_MODES: tuple[tuple[str, ...], ...] = ((),)
NO_DELAY = (
    *("-flags", "low_delay", "-threads", "1"),
    *("-analyzeduration", "100000", "-fpsprobesize", "0"),
)
# For H.264 from a phone, `nobuffer` would throw away the first picture, which all others need.
WEBCAM_INPUT = ("-fflags", "nobuffer", "-probesize", "32", "-rtbufsize", "64M", "-f", "dshow")
# Enough of the stream to find the size of its pictures.
PHONE_INPUT = ("-probesize", "32768", "-f", "h264")
FITTED = (
    f"scale={SIDE}:{SIDE}:force_original_aspect_ratio=decrease:flags=bilinear,"
    f"pad={SIDE}:{SIDE}:(ow-iw)/2:(oh-ih)/2,format=rgb24"
)
# Pictures pass at the moment they come; none is repeated or held back to keep a rhythm.
RAW_OUTPUT = ("-an", "-vf", FITTED, "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1")
SOURCE_SIZE = re.compile(rb"Video:.*?\b(\d{2,5})x(\d{2,5})\b")
MODE_REFUSED = "Could not set video options"
NOT_THERE = "Could not find video device"
IN_USE = ("Could not run graph", "already in use")


@dataclass(frozen=True)
class Camera:
    kind: Literal["webcam", "phone"]
    name: str  # of a webcam its name, of a phone the port on this PC with its H.264 pictures

    @property
    def modes(self) -> tuple[tuple[str, ...], ...]:
        return WEBCAM_MODES if self.kind == "webcam" else PHONE_MODES

    @property
    def can_reopen(self) -> bool:
        """The port of a phone lets in one program, once."""
        return self.kind == "webcam"


@dataclass(frozen=True)
class Shot:
    at: float  # time.monotonic() when the whole picture was here
    pixels: np.ndarray  # SIDE x SIDE x 3


def command(ffmpeg: Path, camera: Camera, mode: tuple[str, ...]) -> list[str]:
    """`mode` is one of the camera's modes."""
    if camera.kind == "webcam":
        source = [*WEBCAM_INPUT, *mode, "-i", f"video={camera.name}"]
    else:
        source = [*PHONE_INPUT, *mode, "-i", f"tcp://127.0.0.1:{int(camera.name)}"]
    words = ("-hide_banner", "-nostdin", "-nostats", "-loglevel", "info")
    return [str(ffmpeg), *words, *NO_DELAY, *source, *RAW_OUTPUT]


class Pictures:
    """Open from the moment it is made. Raises AppError when FFmpeg cannot be started."""

    def __init__(self, ffmpeg: Path, camera: Camera, mode: tuple[str, ...]):
        self._camera = camera
        self._news = threading.Condition()
        self._newest: Shot | None = None
        self._has_ended = False
        self._words: deque[bytes] = deque(maxlen=KEPT_WORDS)
        self._source_size: tuple[int, int] | None = None
        try:
            self._process = subprocess.Popen(
                command(ffmpeg, camera, mode),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=NO_WINDOW,
            )
        except OSError as error:
            raise AppError(
                f"FFmpeg could not be started: {error}",
                "Get FFmpeg again in Settings, under Models",
            ) from error
        self._listening = threading.Thread(target=self._keep_words, daemon=True)
        self._reading = threading.Thread(target=self._read, daemon=True)
        self._listening.start()
        self._reading.start()

    def next(self, patience_s: float) -> Shot | None:
        """The newest picture that was not given yet. None when there is none in that time."""
        with self._news:
            self._news.wait_for(lambda: self._newest or self._has_ended, patience_s)
            shot, self._newest = self._newest, None
            return shot

    @property
    def has_ended(self) -> bool:
        return self._has_ended

    @property
    def refused_mode(self) -> bool:
        return MODE_REFUSED in self._all_words()

    @property
    def problem(self) -> str:
        """Why there are no pictures, in plain words."""
        if self._camera.kind == "phone":
            return "The phone sends no picture. Check its cable, and unlock the phone"
        words = self._all_words()
        name = self._camera.name
        if NOT_THERE in words:
            return f"The webcam '{name}' was not found. Plug it in, or choose another"
        if any(sign in words for sign in IN_USE):
            return (
                f"The webcam '{name}' is in use by another program. Close that program, "
                "or choose another webcam"
            )
        return (
            f"The webcam '{name}' gives no picture. Another program may be using it, or Windows "
            "does not let apps use the camera: look in Windows Settings, Privacy, Camera"
        )

    def small_jpeg(self, shot: Shot, quarters: int) -> bytes:
        """Without the black edges, turned to the left by so many quarters."""
        shown = turned(self._without_edges(shot.pixels), quarters)
        image = Image.fromarray(np.ascontiguousarray(shown))
        image.thumbnail((SMALL_SIDE, SMALL_SIDE), Image.Resampling.BILINEAR)
        file = io.BytesIO()
        image.save(file, "JPEG", quality=JPEG_QUALITY)
        return file.getvalue()

    def close(self) -> None:
        self._process.kill()
        self._reading.join(ENDS_WITHIN_S)

    def _without_edges(self, pixels: np.ndarray) -> np.ndarray:
        if self._source_size is None:
            return pixels
        longest = max(self._source_size)
        width, height = (max(1, size * SIDE // longest) for size in self._source_size)
        left, top = (SIDE - width) // 2, (SIDE - height) // 2
        return pixels[top : top + height, left : left + width]

    def _read(self) -> None:
        with self._process.stdout as stream:
            while (pixels := _whole_picture(stream)) is not None:
                with self._news:
                    self._newest = Shot(time.monotonic(), pixels)
                    self._news.notify_all()
        self._process.wait()
        self._listening.join(ENDS_WITHIN_S)
        with self._news:
            self._has_ended = True
            self._news.notify_all()

    def _keep_words(self) -> None:
        """What FFmpeg says has to be read all the time, or it would stop and wait."""
        with self._process.stderr as stream:
            for words in stream:
                self._words.append(words)
                if self._source_size is None and (found := SOURCE_SIZE.search(words)):
                    self._source_size = int(found[1]), int(found[2])

    def _all_words(self) -> str:
        return b"".join(self._words.copy()).decode("utf-8", errors="replace")


def turned(pixels: np.ndarray, quarters: int) -> np.ndarray:
    """Turned to the left, against the clock, by so many quarters."""
    return np.rot90(pixels, quarters)


def _whole_picture(stream: io.BufferedIOBase) -> np.ndarray | None:
    """None when the stream ends first."""
    pixels = np.empty(PICTURE_BYTES, np.uint8)
    space, filled = memoryview(pixels), 0
    while filled < PICTURE_BYTES:
        count = stream.readinto(space[filled:])
        if not count:
            return None
        filled += count
    return pixels.reshape(SIDE, SIDE, 3)
