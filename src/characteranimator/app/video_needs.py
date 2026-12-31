"""What a video still needs before it can be made, each with the step where it is added."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from characteranimator.ai_folder import AiFolder
from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.layered_videos import LayeredVideos
from characteranimator.app.layers import Layers
from characteranimator.app.sound_shape import sound_seconds
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.videos import VideoLibrary
from characteranimator.config import PROJECT_ROOT, VoiceSettings
from characteranimator.script import spoken_words
from characteranimator.voices.choice import build_request, choose_model, is_configured
from characteranimator.voices.engine import Voice, VoiceError, VoiceModel
from characteranimator.voices.speaking_models import speaking_models

WORDS_PER_SECOND = 2.5  # of someone who speaks calmly
MUCH_LONGER = 3  # a script this many times longer than its recording cannot belong to it


class Step(Enum):
    """The steps of a video that can miss something."""

    CHARACTER = "Character"
    VOICE = "Voice"
    SCRIPT = "Script"


@dataclass(frozen=True)
class Need:
    step: Step
    words: str


@dataclass(frozen=True)
class LayerNeed:
    layer: str  # empty when it is about the whole video
    step: Step
    words: str


class VideoNeeds:
    def __init__(
        self,
        videos: VideoLibrary,
        choices: VideoChoices,
        characters: CharacterLibrary,
        find_ai_folder: Callable[[], AiFolder],
    ):
        self._videos = videos
        self._choices = choices
        self._characters = characters
        self._find_ai_folder = find_ai_folder

    def of(self, video: str) -> list[Need]:
        """In the order of the steps. Empty when the video can be made."""
        found = {
            Step.CHARACTER: self.character(video),
            Step.VOICE: self._voice(video),
            Step.SCRIPT: self._script(video),
        }
        return [Need(step, words) for step, words in found.items() if words]

    def has_words(self, video: str) -> bool:
        """Whether there is a recording or a script."""
        return self._videos.recording(video) is not None or bool(self._script_words(video))

    def recording_is_too_short(self, video: str) -> str:
        """Why the script cannot be what is said in the recording; empty when it can be."""
        recording = self._videos.recording(video)
        seconds = sound_seconds(recording) if recording else None
        if not seconds:
            return ""
        needed = self._script_words(video) / WORDS_PER_SECOND
        if needed < MUCH_LONGER * seconds:
            return ""
        return (
            f"The recording is {_length(seconds)} long, but the script takes about "
            f"{_length(needed)}. They do not belong together."
        )

    def character(self, video: str) -> str:
        """What is wrong with its character; empty when it has one."""
        chosen = self._choices.character(video)
        known = {character.id for character in self._characters.all()}
        if chosen in known:
            return ""
        if not known:
            return "Add a character."
        return (
            f"{chosen} is missing. Choose another character." if chosen else "Choose a character."
        )

    def _voice(self, video: str) -> str:
        if self._videos.recording(video):
            return self.recording_is_too_short(video)
        return self.reading_voice(video)

    def reading_voice(self, video: str) -> str:
        """What is wrong with the voice that reads its script; empty when it can speak."""
        voice = self._choices.settings(video).voice
        if not is_configured(voice):
            return "Add a recording, or choose a voice that reads your script."
        return voice_problem(voice, self._find_ai_folder())

    def _script(self, video: str) -> str:
        if self.has_words(video):
            return ""
        return "Write what your character says."

    def _script_words(self, video: str) -> int:
        return len(spoken_words(self._videos.script(video)))


class LayeredNeeds:
    """What a video with several characters still needs, for each of its layers."""

    def __init__(self, layered: LayeredVideos, needs_of: Callable[[Layers], VideoNeeds]):
        """`needs_of` looks at the layers of one video as at videos with one character."""
        self._layered = layered
        self._needs_of = needs_of

    def of(self, video: str) -> list[LayerNeed]:
        """Empty when every layer can be made."""
        layers = self._layered.layers(video)
        if not layers.names():
            return [LayerNeed("", Step.CHARACTER, "Add a layer for each character.")]
        needs = self._needs_of(layers)
        if self._layered.writing(video) == "together":
            return self._together(video, layers, needs)
        return [
            LayerNeed(layer, need.step, need.words)
            for layer in layers.names()
            for need in needs.of(layer)
        ]

    def _together(self, video: str, layers: Layers, needs: VideoNeeds) -> list[LayerNeed]:
        found = []
        for layer in layers.names():
            has_recording = self._layered.own_recording(video, layer) is not None
            voice = "" if has_recording else needs.reading_voice(layer)
            found += [
                LayerNeed(layer, step, words)
                for step, words in (
                    (Step.CHARACTER, needs.character(layer)),
                    (Step.VOICE, voice),
                )
                if words
            ]
        in_the_way = self._layered.recordings_with_cues(video)
        found += [LayerNeed(layer, Step.VOICE, words) for layer, words in in_the_way.items()]
        return found + self._script(video)

    def _script(self, video: str) -> list[LayerNeed]:
        """What the shared script lacks, and the lines in it that cannot be used."""
        lines = self._layered.lines(video)
        speakers = {line.layer for line in lines}
        silent = {
            layer: name
            for layer, name in self._layered.speaker_names(video).items()
            if layer not in speakers and self._layered.own_recording(video, layer) is None
        }
        if silent and not lines:
            return [LayerNeed("", Step.SCRIPT, "Write what your characters say.")]
        return [
            *(
                LayerNeed(line.layer, Step.SCRIPT, f"Line {line.number}: {line.problem}")
                for line in lines
                if line.problem
            ),
            *(
                LayerNeed(layer, Step.SCRIPT, f"{name} says nothing in the script yet.")
                for layer, name in silent.items()
            ),
        ]


def voice_problem(voice: VoiceSettings, folder: AiFolder) -> str:
    """Why this voice cannot speak now; empty when it can. Starts nothing."""
    if not folder.has_engine:
        return "The voice engine is not downloaded yet."
    installed = _Installed(speaking_models(folder))
    try:
        build_request(voice, choose_model(voice, installed), installed, PROJECT_ROOT)
    except VoiceError as error:
        return f"{error}."
    return ""


@dataclass(frozen=True)
class _Installed:
    """Answers what a voice engine is asked before it speaks."""

    models: list[VoiceModel]

    def list_models(self) -> list[VoiceModel]:
        return self.models

    def list_voices(self) -> list[Voice]:
        return []


def _length(seconds: float) -> str:
    if seconds < 90:
        return f"{seconds:.0f} seconds"
    return f"{seconds / 60:.0f} minutes"
