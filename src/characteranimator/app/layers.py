"""The layers of a video with several characters.

Each layer is a folder inside the video, and is made up like a video with one character. So every
step that makes a video also makes a layer.
"""

from pathlib import Path

from characteranimator.app.video_file import LAYERS_FOLDER, read_details, write_details
from characteranimator.app.videos import StatusReader, VideoLibrary


class Layers(VideoLibrary):
    """The layers of one video, in the order the user gave them."""

    def __init__(self, video_folder: Path, read_status: StatusReader):
        super().__init__(video_folder / LAYERS_FOLDER, read_status, noun="layer")
        self._video_folder = video_folder

    def names(self) -> list[str]:
        """A layer the video does not list yet comes last."""
        there = self._shelf.names()
        listed = [name for name in read_details(self._video_folder).layers if name in there]
        return [*listed, *(name for name in there if name not in listed)]

    def put_in_order(self, names: list[str]) -> None:
        details = read_details(self._video_folder)
        write_details(self._video_folder, details.model_copy(update={"layers": names}))
