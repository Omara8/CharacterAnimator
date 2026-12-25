"""The scrolling list of videos, kept in step with what is on the disk without flickering."""

from collections.abc import Callable

from PySide6.QtWidgets import QVBoxLayout

from characteranimator.app.video_summary import VideoSummary
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.video_line import VideoLine
from characteranimator.window.widgets import text

GAP = 8
ROOM_BELOW = 88  # the last line can be scrolled out from under the floating button


class VideoList(ScrollArea):
    def __init__(self, new_line: Callable[[VideoSummary], VideoLine]):
        """`new_line` makes the line of a video that was not in the list before."""
        self._new_line = new_line
        self._lines: dict[str, VideoLine] = {}
        self._videos: list[VideoSummary] = []
        self._wanted = ""
        self._none_found = text("No video has that in its name", "muted")
        self._none_found.hide()
        self._column = QVBoxLayout()
        self._column.setSpacing(GAP)
        content = QVBoxLayout()
        content.setSpacing(0)
        content.addWidget(self._none_found)
        content.addLayout(self._column)
        content.addSpacing(ROOM_BELOW)
        content.addStretch(1)
        super().__init__(content)

    @property
    def lines(self) -> dict[str, VideoLine]:
        """By the name of the video."""
        return self._lines

    def show_videos(self, videos: list[VideoSummary]) -> None:
        """Only what differs from the last time is touched."""
        if videos == self._videos:
            return
        self._videos = videos
        for name in self._lines.keys() - {video.name for video in videos}:
            self._lines.pop(name).deleteLater()
        for place, video in enumerate(videos):
            if video.name in self._lines:
                self._lines[video.name].show_video(video)
            else:
                self._lines[video.name] = self._new_line(video)
                self._column.insertWidget(place, self._lines[video.name])
        self._filter()

    def search(self, words: str) -> None:
        self._wanted = words.strip().casefold()
        self._filter()

    def _filter(self) -> None:
        found = {name for name in self._lines if self._wanted in name.casefold()}
        for name, line in self._lines.items():
            line.setVisible(name in found)
        self._none_found.setVisible(not found)
