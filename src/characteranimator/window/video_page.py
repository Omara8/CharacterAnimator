"""One open video: the steps from choosing a character to making it, one after the other."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from characteranimator.app.video_needs import Step, VideoNeeds
from characteranimator.app.video_summary import finished_file
from characteranimator.app.videos import VideoLibrary
from characteranimator.window.character_tab import CharacterTab
from characteranimator.window.icons import Drawing
from characteranimator.window.make_tab import MakeTab
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.scheme import Type
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.preview_tab import PreviewTab
from characteranimator.window.script_tab import ScriptTab
from characteranimator.window.short_text import ShortText
from characteranimator.window.style_tab import StyleTab
from characteranimator.window.video_steps import VideoSteps
from characteranimator.window.voice_tab import VoiceTab
from characteranimator.window.widgets import button, row, text

LOOK, PREVIEW, MAKE = "Look", "Preview", "Make"


class VideoPage(QWidget):
    closed = Signal()
    puppet_wanted = Signal()

    def __init__(
        self,
        videos: VideoLibrary,
        needs: VideoNeeds,
        character: CharacterTab,
        voice: VoiceTab,
        script: ScriptTab,
        style: StyleTab,
        preview: PreviewTab,
        make: MakeTab,
        needs_cards: list[NeedsCard],
    ):
        """`needs_cards` are those in `preview` and `make`: they lead back to a step."""
        super().__init__()
        self.setProperty("role", "page")
        self._videos = videos
        self._needs = needs
        self._script = script
        self._preview = preview
        self._video = ""
        self._name = ShortText("", Type.TITLE_LARGE)
        back = IconButton(Drawing.BACK, "Back to your videos")
        back.clicked.connect(self._close)
        self._named = {
            Step.CHARACTER.value: character,
            Step.VOICE.value: voice,
            Step.SCRIPT.value: script,
            LOOK: style,
            PREVIEW: preview,
            MAKE: make,
        }
        self._tabs = VideoSteps(list(self._named))
        self._pages = PageStack()
        for page in self._named.values():
            self._pages.addWidget(page)
        self._tabs.picked.connect(lambda index: self.show_tab(self._pages.widget(index)))
        for part in (character, voice, script, make):
            part.changed.connect(self._show_progress)
        character.puppet_wanted.connect(self.puppet_wanted)
        for needs_card in needs_cards:
            needs_card.step_wanted.connect(lambda step: self.show_tab(self._named[step.value]))
        self._hint = text("", "muted", wrap=True)
        self._before = button("Back", lambda: self._go(-1), Look.TEXT)
        self._next = button("", lambda: self._go(1), Look.FILLED)
        top = row(back, gap=8)
        top.addWidget(self._name, 1)
        bottom = row(self._hint, self._before, self._next, gap=12)
        bottom.setStretch(0, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 12, 24, 16)
        layout.setSpacing(0)
        layout.addLayout(top)
        layout.addWidget(self._tabs)
        layout.addSpacing(16)
        layout.addWidget(self._pages, 1)
        layout.addSpacing(12)
        layout.addLayout(bottom)

    def open_video(self, video: str) -> None:
        """Goes on where something is still missing. A new video starts with its voice."""
        self._script.save()
        self._video = video
        self._name.set_words(video)
        self.show_tab(self._named[self._first_step()])

    def show_tab(self, page: QWidget) -> None:
        """Each step reads the video again, because another one may have changed it."""
        self._script.save()
        page.open_video(self._video)
        self._pages.show_page(page, glide=page is not self._preview)
        self._tabs.choose(self._pages.indexOf(page))
        self._show_progress()

    def hideEvent(self, event: QHideEvent) -> None:
        self._script.save()
        super().hideEvent(event)

    def _first_step(self) -> str:
        needs = [need.step for need in self._needs.of(self._video)]
        if Step.CHARACTER in needs:
            return Step.CHARACTER.value
        if not self._needs.has_words(self._video):
            return Step.VOICE.value
        return needs[0].value if needs else MAKE

    def _show_progress(self) -> None:
        if not self._video:
            return
        needs = {need.step.value: need.words for need in self._needs.of(self._video)}
        is_made = finished_file(self._videos.folder(self._video)) is not None
        done = {step.value: step.value not in needs for step in Step}
        self._tabs.show_done([done.get(name, name == MAKE and is_made) for name in self._named])
        names, index = list(self._named), self._pages.currentIndex()
        self._hint.setText(needs.get(names[index], ""))
        self._before.setVisible(index > 0)
        is_last = index == len(names) - 1
        self._next.setVisible(not is_last)
        if not is_last:
            self._next.setText(f"Next: {names[index + 1]}")

    def _go(self, steps: int) -> None:
        self.show_tab(self._pages.widget(self._pages.currentIndex() + steps))

    def _close(self) -> None:
        self._script.save()
        self.closed.emit()
