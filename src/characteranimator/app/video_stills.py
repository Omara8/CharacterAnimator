"""Keeps one small picture of each finished video, drawn again when the video was made again."""

import os
from pathlib import Path
from threading import Lock

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_summary import VideoSummary
from characteranimator.config import tool_paths
from characteranimator.core.tools import ToolPathError, locate
from characteranimator.stages.common import run_ffmpeg

STILL_FILE = Path("checkpoints", "still.png")  # no step reads this folder
HEIGHT = 144


class VideoStills:
    def __init__(self, settings: SettingsStore, project_root: Path):
        self._settings = settings
        self._project_root = project_root
        self._drawing = Lock()  # a long list must not start many programs at once

    def of(self, video: VideoSummary) -> Path | None:
        """The picture's file, or None for an unfinished video. Drawing it takes a moment."""
        if video.finished_file is None:
            return None
        still = video.folder / STILL_FILE
        with self._drawing:
            if not _is_newer(still, video.finished_file):
                self._draw(video.finished_file, (video.seconds or 0) / 3, still)
        return still

    def _draw(self, video: Path, second: float, still: Path) -> None:
        still.parent.mkdir(exist_ok=True)
        draft = still.with_name(f"draft-{still.name}")
        try:
            self._take(video, second, draft)
            if not draft.is_file():  # the voice was changed and is now longer than the video
                self._take(video, 0, draft)
            if not draft.is_file():
                raise AppError(f"{video.name} has no picture in it")
            os.replace(draft, still)
        finally:
            draft.unlink(missing_ok=True)

    def _take(self, video: Path, second: float, picture: Path) -> None:
        moment = ["-ss", f"{second:.2f}", "-i", str(video), "-frames:v", "1"]
        size = ["-vf", f"scale=-2:{HEIGHT}", "-update", "1"]
        run_ffmpeg(self._ffmpeg(), [*moment, *size, str(picture)], "take a still picture")

    def _ffmpeg(self) -> Path:
        chosen = tool_paths(self._settings.load()).get("ffmpeg")
        try:
            found = locate("ffmpeg", chosen, self._project_root)
        except ToolPathError as error:
            raise AppError(str(error), "Correct its place in Health Check") from error
        if found is None:
            raise AppError("FFmpeg was not found", "Open Health Check to set it up")
        return found.path


def _is_newer(still: Path, video: Path) -> bool:
    return still.is_file() and still.stat().st_mtime >= video.stat().st_mtime
