"""What the app remembers about one video: its character and its own settings (video.json)."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from characteranimator.app.json_file import read_json, write_json

VIDEO_FILE = "video.json"
SCRIPT_FILE = "script.txt"


class VideoDetails(BaseModel):
    model_config = ConfigDict(extra="allow")

    character: str | None = None  # the folder name of a character
    overrides: dict[str, Any] = {}  # settings sections, laid over config.yaml


def read_details(video_folder: Path) -> VideoDetails:
    return read_json(video_folder / VIDEO_FILE, VideoDetails)


def write_details(video_folder: Path, details: VideoDetails) -> None:
    write_json(video_folder / VIDEO_FILE, details)
