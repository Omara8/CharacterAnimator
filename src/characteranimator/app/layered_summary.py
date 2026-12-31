"""One line about a video with several characters for the list, and how long a script will take."""

from dataclasses import replace

from characteranimator.app.sound_shape import sound_seconds
from characteranimator.app.stage_status import StageState
from characteranimator.app.video_needs import WORDS_PER_SECOND
from characteranimator.app.video_summary import (
    VideoSummary,
    summarise,
)
from characteranimator.app.videos import Video
from characteranimator.script import spoken_words
from characteranimator.stages.common import VOICE_FILE

READY_STATES = (StageState.DONE, StageState.NOT_NEEDED)


def summarise_layers(video: Video, layers: list[Video]) -> VideoSummary:
    """`video` has one status for each layer. It is as long as its longest layer.

    There is no finished file, because each layer has one of its own.
    """
    lengths = [sound_seconds(layer.folder / VOICE_FILE) for layer in layers]
    return replace(
        summarise(video),
        note=video.problem or _note(video),
        seconds=max((length for length in lengths if length), default=None),
        finished_file=None,
    )


def expected_seconds(script: str) -> float:
    """About how long it takes to say a script, at a calm pace."""
    return len(spoken_words(script)) / WORDS_PER_SECOND


def _note(video: Video) -> str:
    if not video.stages:
        return "No layers yet"
    failed = next((s for s in video.stages if s.state is StageState.FAILED), None)
    if failed:
        return f"{failed.stage} failed: {failed.reason}"
    ready = sum(layer.state in READY_STATES for layer in video.stages)
    count = len(video.stages)
    return f"{count} layers are ready" if ready == count else f"{ready} of {count} layers are ready"
