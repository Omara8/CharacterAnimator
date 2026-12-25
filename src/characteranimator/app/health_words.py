"""How to get and choose the helper programs, in the words that fit each system."""

import sys
from dataclasses import dataclass, replace

from characteranimator.places import IS_PACKAGED


@dataclass(frozen=True)
class HealthWords:
    graphics_fix: str
    ffmpeg_fix: str
    ffmpeg_page: str
    ffprobe_file: str  # its name beside FFmpeg
    rhubarb_missing: str
    rhubarb_not_ready: str
    speech_missing: str = (
        "Get every file of a faster-whisper model into one folder, then press Browse and choose "
        "that folder."
    )
    voice_engine_missing: str = (
        "Press Browse and choose the folder for AI models, which has the voice engine in it."
    )


WINDOWS = HealthWords(
    graphics_fix=(
        "Install the newest driver from the maker of your graphics card, then press Re-check."
    ),
    ffmpeg_fix="Get the 'essentials' build, unpack it, then press Browse and choose ffmpeg.exe.",
    ffmpeg_page="https://www.gyan.dev/ffmpeg/builds/",
    ffprobe_file="ffprobe.exe",
    rhubarb_missing=(
        "Get the Windows zip, unpack all of it, then press Browse and choose rhubarb.exe."
    ),
    rhubarb_not_ready=(
        "Unpack the whole zip again: the folder 'res' must stay next to rhubarb.exe."
    ),
)
MACOS = HealthWords(
    graphics_fix="Install the newest macOS update for this Mac, then press Re-check.",
    ffmpeg_fix=(
        "Get FFmpeg and ffprobe for macOS, put both in one folder, then press Browse and choose "
        "ffmpeg. If macOS blocks them, allow them in System Settings, Privacy & Security."
    ),
    ffmpeg_page="https://ffmpeg.org/download.html#build-mac",
    ffprobe_file="ffprobe",
    rhubarb_missing=(
        "Get the macOS zip, unpack all of it, then press Browse and choose rhubarb. If macOS "
        "blocks it, allow it in System Settings, Privacy & Security."
    ),
    rhubarb_not_ready=(
        "Unpack the whole zip again: the folder 'res' must stay next to rhubarb. If macOS blocks "
        "it, allow it in System Settings, Privacy & Security."
    ),
)
LINUX = HealthWords(
    graphics_fix="Install the newest driver for your graphics card, then press Re-check.",
    ffmpeg_fix=(
        "Install ffmpeg with the software manager of your system, then press Re-check. Or get a "
        "build, unpack it, then press Browse and choose ffmpeg."
    ),
    ffmpeg_page="https://ffmpeg.org/download.html#build-linux",
    ffprobe_file="ffprobe",
    rhubarb_missing="Get the Linux zip, unpack all of it, then press Browse and choose rhubarb.",
    rhubarb_not_ready="Unpack the whole zip again: the folder 'res' must stay next to rhubarb.",
)


DOWNLOAD = "Open Settings, then Models, and download it there. Then press Re-check."


def health_words(system: str = sys.platform, is_packaged: bool = IS_PACKAGED) -> HealthWords:
    """The packaged app sends the user to its own downloads."""
    words = {"win32": WINDOWS, "darwin": MACOS}.get(system, LINUX)
    if not is_packaged:
        return words
    return replace(
        words,
        ffmpeg_fix=DOWNLOAD,
        rhubarb_missing=DOWNLOAD,
        rhubarb_not_ready=DOWNLOAD,
        speech_missing=DOWNLOAD,
        voice_engine_missing=DOWNLOAD,
    )
