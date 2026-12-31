"""One open video with one character: from choosing the character to making the video."""

from PySide6.QtCore import Signal

from characteranimator.app.video_needs import Step, VideoNeeds
from characteranimator.app.video_summary import finished_file
from characteranimator.app.videos import VideoLibrary
from characteranimator.window.character_tab import CharacterTab
from characteranimator.window.make_tab import MakeTab
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.preview_tab import PreviewTab
from characteranimator.window.script_tab import ScriptTab
from characteranimator.window.step_frame import LOOK, MAKE, PREVIEW, StepFrame
from characteranimator.window.style_tab import StyleTab
from characteranimator.window.voice_tab import VoiceTab

OWN_STEPS = (Step.CHARACTER, Step.VOICE, Step.SCRIPT)


class VideoPage(StepFrame):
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
        self._videos = videos
        self._needs = needs
        self._script = script
        super().__init__(
            {
                Step.CHARACTER.value: character,
                Step.VOICE.value: voice,
                Step.SCRIPT.value: script,
                LOOK: style,
                PREVIEW: preview,
                MAKE: make,
            }
        )
        for part in (character, voice, script, make):
            part.changed.connect(self._show_progress)
        character.puppet_wanted.connect(self.puppet_wanted)
        for needs_card in needs_cards:
            needs_card.step_wanted.connect(lambda step: self.show_tab(self._named[step.value]))

    def open_video(self, video: str) -> None:
        """Goes on where something is still missing. A new video starts with its voice."""
        self.open_at(video, self._first_step(video))

    def _save(self) -> None:
        self._script.save()

    def _first_step(self, video: str) -> str:
        needs = [need.step for need in self._needs.of(video)]
        if Step.CHARACTER in needs:
            return Step.CHARACTER.value
        if not self._needs.has_words(video):
            return Step.VOICE.value
        return needs[0].value if needs else MAKE

    def _progress(self) -> tuple[set[str], str]:
        needs = {need.step.value: need.words for need in self._needs.of(self._video)}
        done = {step.value for step in OWN_STEPS if step.value not in needs}
        if finished_file(self._videos.folder(self._video)) is not None:
            done.add(MAKE)
        return done, needs.get(self._step, "")
