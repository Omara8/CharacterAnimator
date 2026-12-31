"""Streams raw frames into FFmpeg, which writes a ProRes 4444 file with transparency."""

import contextlib
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

from characteranimator.core.processes import NO_WINDOW
from characteranimator.core.stage import StageError

STDERR_TAIL_CHARS = 600


RAW_INPUT = ("-f", "rawvideo", "-pix_fmt", "rgba")
PREVIEW_BACKGROUND = "0x20242c"


H264_QUALITY = ("-c:v", "libx264", "-preset", "fast", "-crf", "15")
BT709 = ("-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709")


@dataclass(frozen=True)
class FrameFormat:
    width: int
    height: int
    fps: int


def _raw_frames(ffmpeg: Path, frame: FrameFormat) -> list[str]:
    size = ("-s", f"{frame.width}x{frame.height}", "-r", str(frame.fps))
    return [str(ffmpeg), "-y", "-v", "error", *RAW_INPUT, *size, "-i", "-"]


def h264_command(ffmpeg: Path, frame: FrameFormat, output: Path) -> list[str]:
    """Raw frames in, a high quality H.264 file out that every player and YouTube accept."""
    to_video = ("-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p")
    return [*_raw_frames(ffmpeg, frame), *to_video, *H264_QUALITY, *BT709, "-an", str(output)]


def voice_for(seconds: float, bitrate: str, starts_s: float = 0) -> list[str]:
    """The voice from `starts_s` on, then silence, ending exactly with the pictures.

    The length is given because `-shortest` sometimes misses the end of a silence without end,
    and FFmpeg then never stops.
    """
    return _sound_until(seconds, starts_s, "aac", "-b:a", bitrate)


def _sound_until(seconds: float, starts_s: float, *codec: str) -> list[str]:
    delayed = f"adelay={round(starts_s * 1000)}:all=1,apad"
    return ["-af", delayed, "-c:a", *codec, "-t", f"{seconds:.6f}"]


def new_sound_arguments(
    film: Path, sound: Path, seconds: float, starts_s: float, target: Path
) -> list[str]:
    """The same pictures, copied, with `sound` in place of any the film had. A .mov gets it as it
    is, which editing programs like best."""
    is_movie = target.suffix == ".mov"
    codec = ("pcm_s16le",) if is_movie else ("aac", "-b:a", "256k")
    at_the_front = () if is_movie else ("-movflags", "+faststart")
    return [
        *("-i", str(film), "-i", str(sound), "-map", "0:v", "-map", "1:a", "-c:v", "copy"),
        *_sound_until(seconds, starts_s, *codec),
        *(*at_the_front, str(target)),
    ]


def silent_arguments(film: Path, target: Path) -> list[str]:
    """The same pictures, copied, without a sound."""
    return ["-i", str(film), "-map", "0:v", "-c", "copy", "-an", str(target)]


def plain_colour_arguments(
    avatar: Path, voice: Path, frame: FrameFormat, seconds: float, colour: str, target: Path
) -> list[str]:
    """A see-through video laid on `colour` (0xrrggbb), with the voice, as a file every
    player accepts."""
    plain = f"color=c={colour}:s={frame.width}x{frame.height}:r={frame.fps},format=gbrp[bg];"
    laid = "[bg][0:v]overlay=shortest=1:format=gbrp,scale=out_color_matrix=bt709:out_range=tv"
    return [
        *("-i", str(avatar), "-i", str(voice)),
        *("-filter_complex", f"{plain}{laid},format=yuv420p[v]", "-map", "[v]", "-map", "1:a"),
        *H264_QUALITY,
        *BT709,
        *voice_for(seconds, "256k"),
        *("-movflags", "+faststart", str(target)),
    ]


def prores_command(ffmpeg: Path, frame: FrameFormat, output: Path) -> list[str]:
    """Raw RGBA frames in, ProRes 4444 with transparency out."""
    return [
        *_raw_frames(ffmpeg, frame),
        "-c:v",
        "prores_ks",
        "-profile:v",
        "4444",
        "-pix_fmt",
        "yuva444p10le",
        "-vendor",
        "apl0",
        "-an",
        str(output),
    ]


def preview_command(
    ffmpeg: Path,
    frame: FrameFormat,
    voice: Path,
    output: Path,
    seconds: float,
    voice_starts_s: float,
    background: str = PREVIEW_BACKGROUND,
) -> list[str]:
    """Raw RGBA frames laid over `background`, with the voice, as a small H.264 file."""
    size = f"{frame.width}x{frame.height}"
    ground = f"color=c={background}:s={size}:r={frame.fps}[bg];"
    return [
        *_raw_frames(ffmpeg, frame),
        "-i",
        str(voice),
        "-filter_complex",
        ground + "[bg][0:v]overlay=shortest=1,format=yuv420p[v]",
        "-map",
        "[v]",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        *voice_for(seconds, "160k", voice_starts_s),
        str(output),
    ]


class FfmpegEncoder:
    """Use as a context manager: `with FfmpegEncoder(command, w, h) as encoder: ...`."""

    def __init__(self, command: list[str], width: int, height: int):
        self.command = command
        self.frame_bytes = width * height * 4
        self._errors = tempfile.TemporaryFile()  # noqa: SIM115 (closed in _finish)
        self._process: subprocess.Popen | None = None
        self._outcome: str | None = None

    def __enter__(self) -> "FfmpegEncoder":
        try:
            self._process = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stderr=self._errors,
                creationflags=NO_WINDOW,
            )
        except OSError as error:
            self._errors.close()
            raise StageError(f"Could not start FFmpeg: {error}") from error
        return self

    def write(self, frame: bytes) -> None:
        if len(frame) != self.frame_bytes:
            raise ValueError(f"a frame must be {self.frame_bytes} bytes, got {len(frame)}")
        try:
            self._process.stdin.write(frame)
        except OSError:
            raise StageError(f"FFmpeg stopped early: {self._finish()}") from None

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exception_type is not None:
            self._process.kill()  # without a first picture, FFmpeg would wait for ever
        message = self._finish()
        if exception_type is None and message:
            raise StageError(f"FFmpeg could not write the video: {message}")

    def _finish(self) -> str:
        """Close the pipe, wait for FFmpeg, and return its error text ('' when it succeeded)."""
        if self._outcome is None:
            process = self._process
            with contextlib.suppress(OSError):
                process.stdin.close()
            code = process.wait()
            self._errors.seek(0)
            text = self._errors.read().decode("utf-8", errors="replace").strip()
            self._errors.close()
            if code == 0:
                self._outcome = ""
            else:
                self._outcome = text[-STDERR_TAIL_CHARS:] or f"exit code {code}"
        return self._outcome
