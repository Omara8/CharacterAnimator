"""The list of videos and the one that is open, in the same place."""

from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.video_page import VideoPage
from characteranimator.window.videos_page import VideosPage


class VideosScreen(PageStack):
    def __init__(self, videos: VideosPage, video: VideoPage):
        super().__init__()
        self._video = video
        self.addWidget(videos)
        self.addWidget(video)
        videos.opened.connect(self._open)
        video.closed.connect(lambda: self.show_page(videos))

    @property
    def shows_a_video(self) -> bool:
        return self.currentWidget() is self._video

    def _open(self, name: str) -> None:
        self._video.open_video(name)
        self.show_page(self._video)
