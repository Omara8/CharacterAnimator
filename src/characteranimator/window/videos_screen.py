"""The list of videos and the one that is open, in the same place."""

from collections.abc import Callable

from characteranimator.window.layered_page import LayeredPage
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.video_page import VideoPage
from characteranimator.window.videos_page import VideosPage


class VideosScreen(PageStack):
    def __init__(
        self,
        videos: VideosPage,
        video: VideoPage,
        layered: LayeredPage,
        is_layered: Callable[[str], bool],
    ):
        """`layered` shows the videos with several characters, which `is_layered` tells apart."""
        super().__init__()
        self._videos = videos
        self._video = video
        self._layered = layered
        self._is_layered = is_layered
        self.addWidget(videos)
        videos.opened.connect(self._open)
        for page in (video, layered):
            self.addWidget(page)
            page.closed.connect(lambda: self.show_page(videos))

    @property
    def shows_a_video(self) -> bool:
        return self.currentWidget() is not self._videos

    def _open(self, name: str) -> None:
        page = self._layered if self._is_layered(name) else self._video
        page.open_video(name)
        self.show_page(page)
