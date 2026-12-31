"""What the app remembers about one video: its character and its own settings (video.json)."""

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from characteranimator.app.json_file import read_json, write_json

VIDEO_FILE = "video.json"
SCRIPT_FILE = "script.txt"
LAYERS_FOLDER = "layers"


class VideoDetails(BaseModel):
    model_config = ConfigDict(extra="allow")

    character: str | None = None  # the folder name of a character
    overrides: dict[str, Any] = {}  # settings sections, laid over config.yaml
    kind: Literal["single", "layered"] = "single"  # layered: one layer for each character
    writing: Literal["together", "apart"] = "together"  # one script for all layers, or one each
    layers: list[str] = []  # the folder names of the layers, in their order


def read_details(video_folder: Path) -> VideoDetails:
    return read_json(video_folder / VIDEO_FILE, VideoDetails)


def write_details(video_folder: Path, details: VideoDetails) -> None:
    write_json(video_folder / VIDEO_FILE, details)
