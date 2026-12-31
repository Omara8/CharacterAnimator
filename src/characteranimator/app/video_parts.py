"""Everything that is filmed by itself: videos with one character, and the layers of the others."""

from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.app.layers import Layers
from characteranimator.app.video_file import LAYERS_FOLDER, VideoDetails, read_details
from characteranimator.app.videos import VideoLibrary, recording_in


@dataclass(frozen=True)
class VideoPart:
    video: str  # the video it is, or belongs to
    folder: Path
    details: VideoDetails


def parts_of(videos: VideoLibrary) -> list[VideoPart]:
    """Quick enough for a whole list of videos: how far each one is, is not looked at."""
    return [part for video in videos.names() for part in _parts(video, videos.folder(video))]


def has_own_recording(folder: Path) -> bool:
    """Whether the user's own recording speaks in a video or layer, so that no voice is needed.

    The recording of a layer with a shared script was made by a voice, and does not count.
    """
    return recording_in(folder) is not None and not _shares_a_script(folder)


def _shares_a_script(folder: Path) -> bool:
    if folder.parent.name != LAYERS_FOLDER:
        return False
    return _details_in(folder.parent.parent).writing == "together"


def _parts(video: str, folder: Path) -> list[VideoPart]:
    details = _details_in(folder)
    if details.kind == "single":
        return [VideoPart(video, folder, details)]
    layers = Layers(folder, lambda _folder: [])
    folders = [layers.folder(name) for name in layers.names()]
    return [VideoPart(video, layer, _details_in(layer)) for layer in folders]


def _details_in(folder: Path) -> VideoDetails:
    """Those of a damaged file count as empty; the video itself says that it is damaged."""
    try:
        return read_details(folder)
    except AppError:
        return VideoDetails()
