"""Where the voice comes from: a recording, or a voice that reads the script. All set up here."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.sound_shape import sound_seconds
from characteranimator.app.video_needs import VideoNeeds
from characteranimator.app.videos import RECORDING_FILES, VideoLibrary
from characteranimator.app.voice_keeping import VideoVoice, keep_sample
from characteranimator.voices.choice import is_configured
from characteranimator.voices.generator import LONGEST_SAMPLE_SECONDS
from characteranimator.window.choice_cards import ChoiceCard, ChoiceCards
from characteranimator.window.file_drop import FileDrop
from characteranimator.window.file_picking import choose_file
from characteranimator.window.folding import Fold, Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.material import dialogs
from characteranimator.window.material.buttons import Look
from characteranimator.window.recording_view import RecordingView
from characteranimator.window.settings_parts import card, fill_page
from characteranimator.window.theme import Tone
from characteranimator.window.voice_preset_card import VoicePresetCard
from characteranimator.window.voice_settings import VoiceSettingsCard
from characteranimator.window.widgets import button, column, error_words, row, sign

RECORDING, SCRIPT = "recording", "script"
NARROWEST, WIDEST = 240, 414
SIGN = 32
TAKE_OUT = (
    "A video has either a recording or a voice made from the script. The recording is moved to "
    "the .trash folder of this video. Your own file stays where it is."
)


class VoiceTab(QWidget):
    changed = Signal()

    def __init__(
        self,
        videos: VideoLibrary,
        needs: VideoNeeds,
        voice: VideoVoice,
        settings: VoiceSettingsCard,
        samples: Path,
        preset: VoicePresetCard,
    ):
        """`settings` sets up what `voice` keeps. `samples` is the folder for copied voices."""
        super().__init__()
        self._videos = videos
        self._needs = needs
        self._voice = voice
        self._settings = settings
        self._samples = samples
        self._preset = preset
        self._video = ""
        self._picked: dict[str, str] = {}  # what was pressed for each video since the app started
        self._message = Notice(Tone.BAD, gap=12)
        self._sources = ChoiceCards(NARROWEST, WIDEST)
        self._sources.offer(
            {
                RECORDING: ChoiceCard(
                    sign(Drawing.MICROPHONE, SIGN),
                    "I have a recording",
                    "Your own voice, as you recorded it. The app writes down the words by itself.",
                ),
                SCRIPT: ChoiceCard(
                    sign(Drawing.PAGE, SIGN),
                    "Make the voice from my script",
                    "You write the words. A voice copied from a short sound file reads them.",
                ),
            }
        )
        self._sources.picked.connect(self._pick)
        top = QWidget()
        about = card("Where does the voice come from?", "", self._sources)
        top.setLayout(column(about, self._message, gap=0))
        self._recorded = Fold(self._recording_card(), gap=12)
        self._made = Fold(settings, gap=12)
        settings.changed.connect(self.changed)
        preset.changed.connect(self.changed)
        self._sound = Fold(preset, gap=12)
        parts = QWidget()
        parts.setLayout(column(top, self._recorded, self._made, self._sound, gap=0))
        fill_page(self, parts)

    @property
    def source(self) -> str | None:
        """What is shown as chosen; None until the user chose one."""
        if self._videos.recording(self._video):
            return RECORDING
        if self._video in self._picked:
            return self._picked[self._video]
        return SCRIPT if is_configured(self._voice.read()) else None

    def open_video(self, video: str) -> None:
        self._video = self._voice.video = video
        self._message.leave()
        self._settings.look()
        self._preset.open_video(video)
        self._refresh()

    def _recording_card(self) -> QWidget:
        suffixes = tuple(RECORDING_FILES)
        self._drop = FileDrop(
            suffixes,
            "Drop your recording here",
            "A .wav or .mp3 file with everything your character says.",
            button("Browse…", self._browse, Look.TONAL),
        )
        self._recording = RecordingView(suffixes)
        self._recording.replace_wanted.connect(self._browse)
        self._recording.remove_wanted.connect(self._remove)
        for place in (self._drop, self._recording):
            place.dropped.connect(self._use)
        self._too_short = Notice(Tone.WARNING, gap=12)
        self._copy = button("Read my script in this voice", self._copy_voice, Look.TONAL)
        parts = column(self._drop, self._recording, self._too_short, gap=0)
        parts.addSpacing(12)
        parts.addLayout(row(self._copy, None))
        return card("Your recording", "", parts)

    def _refresh(self) -> None:
        source, recording = self.source, self._videos.recording(self._video)
        self._sources.choose(source)
        self._recorded.set_open(source == RECORDING)
        self._made.set_open(source == SCRIPT)
        self._sound.set_open(source is not None)
        if recording:
            self._recording.show_file(recording)
        self._drop.setVisible(recording is None)
        self._recording.setVisible(recording is not None)
        seconds = sound_seconds(recording) if recording else None
        self._copy.setVisible(bool(seconds) and seconds <= LONGEST_SAMPLE_SECONDS)
        problem = self._needs.recording_is_too_short(self._video)
        if problem:
            self._too_short.say(problem, Tone.WARNING)
        else:
            self._too_short.leave()

    def _pick(self, source: str) -> None:
        if source == SCRIPT and self._videos.recording(self._video):
            if not dialogs.ask(self, "Take the recording out?", TAKE_OUT, "Take it out"):
                return
            self._change(lambda: self._videos.remove_recording(self._video))
        self._picked[self._video] = source
        self._refresh()
        self.changed.emit()

    def _browse(self) -> None:
        if chosen := choose_file(self, "Choose a recording", "Sound (*.wav *.mp3)"):
            self._use(chosen)

    def _use(self, file: Path) -> None:
        self._change(lambda: self._videos.set_recording(self._video, file))

    def _remove(self) -> None:
        self._picked[self._video] = RECORDING
        self._change(lambda: self._videos.remove_recording(self._video))

    def _copy_voice(self) -> None:
        """The recording is not the voice any more, but the example that a voice is copied from."""

        def copy() -> None:
            recording = self._videos.recording(self._video)
            sample = keep_sample(recording, self._video, self._samples)
            self._voice.write({"voice": None, "sample": str(sample), "sample_text": None})
            self._videos.remove_recording(self._video)

        self._picked[self._video] = SCRIPT
        self._change(copy)
        self._settings.look()

    def _change(self, change: Callable[[], object]) -> None:
        self._message.leave()
        try:
            change()
        except (AppError, OSError) as error:
            self._message.say(error_words(error), Tone.BAD)
        self._refresh()
        self.changed.emit()
