"""Draws a whole performance in short pieces, several side by side, and joins them into one file.

Finished pieces stay on disk when the drawing is stopped, and the next run goes on after them.
"""

import hashlib
import multiprocessing
import os
import shutil
from collections.abc import Callable
from concurrent.futures import FIRST_EXCEPTION, ProcessPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import numpy as np

from characteranimator.core.encoder import FfmpegEncoder, FrameFormat
from characteranimator.core.graphics import open_graphics
from characteranimator.figure.backdrop import Backdrop
from characteranimator.figure.character import load_character
from characteranimator.figure.performance_file import Performance
from characteranimator.figure.placement import Placement
from characteranimator.figure.renderer import FigureRenderer

MOST_CAMERAS = 4  # each holds roughly half a gigabyte of graphics memory at 1080p
FEWEST_FRAMES = 300
PIECE_FRAMES = 120  # the most each camera can lose when it is stopped
REPORT_EVERY_S = 0.5
KEPT_FOLDER = "unfinished-film"

Command = Callable[[Path, FrameFormat, Path], list[str]]  # program, frames, output


@dataclass(frozen=True)
class FilmJob:
    model: Path
    performance: Path
    frame: FrameFormat
    placement: Placement
    backdrop: Backdrop
    ffmpeg: Path
    command: Command  # how FFmpeg writes one piece
    suffix: str
    microphone: int = 0  # its side, as FigureRenderer takes it

    @property
    def fingerprint(self) -> str:
        """Changes when anything changes that can be seen in the pictures."""
        here = Path(__file__).parent
        drawing_code = sorted([*here.glob("*.py"), *here.glob("shaders/*")])
        contents = [_hash(file) for file in (self.model, self.performance, *drawing_code)]
        writing = self.command(self.ffmpeg, self.frame, Path(f"piece{self.suffix}"))
        look = (contents, self.placement, self.backdrop, self.microphone, writing)
        return hashlib.sha256(repr(look).encode()).hexdigest()


def _hash(file: Path) -> str:
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass(frozen=True)
class Piece:
    first: int
    last: int  # the frame after its last one
    file: Path

    @property
    def frames(self) -> int:
        return self.last - self.first

    @property
    def is_ready(self) -> bool:
        return self.file.is_file()

    @property
    def draft(self) -> Path:
        """Where it is written. It gets its real name only when every frame is in it."""
        return self.file.with_name(f"draft-{self.file.name}")

    def accept(self) -> None:
        with self.draft.open("r+b") as written:
            os.fsync(written.fileno())  # a power cut must not leave a good name on half a file
        os.replace(self.draft, self.file)


class KeptPieces:
    """The pieces of one film, in a folder that outlives a stop. Another film starts it empty."""

    def __init__(self, job: FilmJob, frames: int):
        self._folder = job.performance.parent / KEPT_FOLDER
        self._note = self._folder / "made-from.txt"
        self._fingerprint = f"{job.fingerprint} {frames} {PIECE_FRAMES}"
        self.all = [
            Piece(first, min(first + PIECE_FRAMES, frames), self._folder / f"{i:04d}{job.suffix}")
            for i, first in enumerate(range(0, frames, PIECE_FRAMES))
        ]

    def open(self) -> None:
        if self._note.is_file() and self._note.read_text(encoding="utf-8") == self._fingerprint:
            self._remove_drafts()
            return
        self.remove()
        self._folder.mkdir()
        self._note.write_text(self._fingerprint, encoding="utf-8")

    def leave(self) -> None:
        """After a stop or a fault: only finished pieces stay."""
        self._remove_drafts()
        if not any(piece.is_ready for piece in self.all):
            self.remove()

    def remove(self) -> None:
        if self._folder.exists():
            shutil.rmtree(self._folder)

    def _remove_drafts(self) -> None:
        for piece in self.all:
            piece.draft.unlink(missing_ok=True)


class _Shared:
    """What every drawing process reports to: frames done so far, and whether to stop."""

    done = None
    stop = None


def _share(done, stop) -> None:
    _Shared.done, _Shared.stop = done, stop


class _Camera:
    """One per drawing process, kept between pieces because it is slow to set up."""

    _ready: ClassVar["_Camera | None"] = None

    def __init__(self, job: FilmJob):
        gpu = open_graphics()
        self.card = gpu.info["GL_RENDERER"]
        self._job = job
        self._performance = Performance.load(job.performance)
        self._renderer = FigureRenderer(
            gpu,
            load_character(job.model),
            *job.placement.picture_size,
            backdrop=job.backdrop,
            microphone=job.microphone,
        )

    @classmethod
    def of(cls, job: FilmJob) -> "_Camera":
        if cls._ready is None:
            cls._ready = cls(job)
        return cls._ready

    def picture(self, index: int) -> bytes:
        return self._job.placement.place(self._renderer.render(self._performance.frame(index)))


def _film_piece(job: FilmJob, piece: Piece) -> str:
    """Draw some of the frames into their own file. Returns the graphics card's name."""
    camera = _Camera.of(job)
    size = job.frame.width, job.frame.height
    with FfmpegEncoder(job.command(job.ffmpeg, job.frame, piece.draft), *size) as encoder:
        for index in range(piece.first, piece.last):
            if _Shared.stop.is_set():
                return camera.card
            encoder.write(camera.picture(index))
            with _Shared.done.get_lock():
                _Shared.done.value += 1
    piece.accept()
    return camera.card


def camera_count(frames: int) -> int:
    return int(np.clip(min(frames // FEWEST_FRAMES, (os.cpu_count() or 1) // 3), 1, MOST_CAMERAS))


@dataclass(frozen=True)
class Filmed:
    card: str  # empty when every frame was already there
    reused_frames: int


def film(
    job: FilmJob,
    frames: int,
    join: Callable[[list[Path]], None],
    on_progress: Callable[[float], None],
    check_stop: Callable[[], None],
) -> Filmed:
    """Draw every frame that is not there yet, then hand the pieces to `join`, in order.

    `check_stop` raises when the user wants to stop; that ends the drawing and passes on.
    """
    kept = KeptPieces(job, frames)
    kept.open()
    try:
        missing = [piece for piece in kept.all if not piece.is_ready]
        to_draw = sum(piece.frames for piece in missing)
        reused = frames - to_draw

        def report(drawn: int) -> None:
            check_stop()
            on_progress((reused + drawn) / frames)

        report(0)
        card = _draw(job, missing, camera_count(to_draw), report) if missing else ""
        join([piece.file for piece in kept.all])
    except BaseException:
        kept.leave()
        raise
    kept.remove()
    return Filmed(card, reused)


def _draw(job: FilmJob, pieces: list[Piece], cameras: int, report: Callable[[int], None]) -> str:
    context = multiprocessing.get_context("spawn")
    done, stop = context.Value("i", 0), context.Event()
    with ProcessPoolExecutor(cameras, context, _share, (done, stop)) as pool:
        jobs = [pool.submit(_film_piece, job, piece) for piece in pieces]
        try:
            while not all(one.done() for one in jobs):
                finished, _ = wait(jobs, REPORT_EVERY_S, FIRST_EXCEPTION)
                for one in finished:
                    one.result()  # raises what went wrong in there
                report(done.value)
            return [one.result() for one in jobs][0]
        except BaseException:
            stop.set()  # the pieces being drawn end at their next frame
            pool.shutdown(cancel_futures=True)
            raise
