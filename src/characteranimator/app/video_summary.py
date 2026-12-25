"""One line about a video for the list: its style, length, how far it is, and its finished file."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import soundfile

from characteranimator.app.stage_status import StageState, StageStatus
from characteranimator.app.videos import Video

SEE_THROUGH_FILE = "avatar.mov"
FINISHED_FILES = ("video.mp4", SEE_THROUGH_FILE)
VOICE_FILE = "voice.wav"


class VoicePlace(Enum):
    """Where the voice of a finished video is."""

    INSIDE = "inside"
    BESIDE = "beside"
    MISSING = "missing"

    def file_for(self, finished: Path) -> Path | None:
        """The sound file to play along with the video, if it needs one."""
        return finished.with_name(VOICE_FILE) if self is VoicePlace.BESIDE else None


class Progress(Enum):
    READY = "Ready"
    FAILED = "Failed"
    NEEDS_APPROVAL = "Needs approval"
    OUT_OF_DATE = "Out of date"
    WAITING = "Waiting"


# The first of these that any step is in decides the whole video.
DECIDING_STATES = (
    (StageState.FAILED, Progress.FAILED),
    (StageState.NEEDS_APPROVAL, Progress.NEEDS_APPROVAL),
    (StageState.OUT_OF_DATE, Progress.OUT_OF_DATE),
    (StageState.WAITING, Progress.WAITING),
)


@dataclass(frozen=True)
class VideoSummary:
    name: str
    folder: Path
    progress: Progress
    note: str
    seconds: float | None  # None until there is a voice
    finished_file: Path | None


def summarise(video: Video) -> VideoSummary:
    progress = _progress(video.stages)
    return VideoSummary(
        name=video.name,
        folder=video.folder,
        progress=progress,
        note=video.problem or _note(video, progress),
        seconds=sound_seconds(video.folder / VOICE_FILE),
        finished_file=finished_file(video.folder),
    )


def _progress(stages: list[StageStatus]) -> Progress:
    states = {stage.state for stage in stages}
    if not states:
        return Progress.WAITING
    return next((word for state, word in DECIDING_STATES if state in states), Progress.READY)


def _note(video: Video, progress: Progress) -> str:
    if not video.has_script and video.recording is None:
        return "No script or recording yet"
    if progress is Progress.OUT_OF_DATE:
        first = next(s for s in video.stages if s.state is StageState.OUT_OF_DATE)
        return f"{first.stage.capitalize()} is out of date: {first.reason}"
    if progress is Progress.FAILED:
        first = next(s for s in video.stages if s.state is StageState.FAILED)
        return f"{first.stage.capitalize()} failed: {first.reason}"
    finished = [stage.finished_at for stage in video.stages if stage.finished_at]
    if progress is Progress.READY and finished:
        return f"Finished {max(finished).astimezone():%d %b %Y}"
    return ""


def sound_seconds(voice: Path) -> float | None:
    """None when the file cannot be read as sound."""
    try:
        return soundfile.info(voice).duration
    except (OSError, soundfile.LibsndfileError):
        return None


def voice_place(finished: Path) -> VoicePlace:
    """A voice that is newer than a see-through video does not belong to it."""
    if finished.name != SEE_THROUGH_FILE:
        return VoicePlace.INSIDE
    voice = finished.with_name(VOICE_FILE)
    fits = voice.is_file() and voice.stat().st_mtime <= finished.stat().st_mtime
    return VoicePlace.BESIDE if fits else VoicePlace.MISSING


def finished_file(folder: Path) -> Path | None:
    """The newest one, in case the style was changed and both kinds are there."""
    found = [folder / name for name in FINISHED_FILES if (folder / name).is_file()]
    return max(found, key=lambda path: path.stat().st_mtime, default=None)
