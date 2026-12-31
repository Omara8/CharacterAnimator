"""The layers of the video that is open, in the form its steps need them."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.layered_videos import LayeredVideos
from characteranimator.app.layers import Layers
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.shared_script import script_of
from characteranimator.app.video_choices import VideoChoices
from characteranimator.character_kind import CharacterKind
from characteranimator.performance.tags import Tag, camera_tags, own_tags


@dataclass(frozen=True)
class OpenLayer:
    id: str
    name: str  # in the script, and everywhere on the screen
    character: Character | None  # None when it is gone

    @property
    def is_puppet(self) -> bool:
        return self.character is not None and self.character.kind is CharacterKind.PUPPET


class OpenLayers:
    """Every step of a video shares one of these. `open` comes before anything else."""

    library: Layers
    choices: VideoChoices  # what each layer is made with, by its id

    def __init__(
        self,
        videos: LayeredVideos,
        characters: CharacterLibrary,
        cameras: CameraLibrary,
        settings: SettingsStore,
    ):
        self.videos = videos
        self.characters = characters
        self._cameras = cameras
        self._settings = settings
        self.video = ""
        self._chosen = ""

    def open(self, video: str) -> None:
        self.video = video
        self.library = self.videos.layers(video)
        self.choices = VideoChoices(self.library, self._settings)

    def all(self) -> list[OpenLayer]:
        """In the order the user gave them."""
        characters = {character.id: character for character in self.characters.all()}
        return [
            OpenLayer(layer, name, characters.get(self.choices.character(layer)))
            for layer, name in self.videos.speaker_names(self.video).items()
        ]

    @property
    def chosen(self) -> str:
        """The layer that is worked on, the same in every step. Empty when there are none."""
        names = self.library.names()
        return self._chosen if self._chosen in names else next(iter(names), "")

    def choose(self, layer: str) -> None:
        self._chosen = layer

    @property
    def share_a_script(self) -> bool:
        return self.videos.writing(self.video) == "together"

    def recording(self, layer: str) -> Path | None:
        """The one the user gave the layer."""
        return self.videos.own_recording(self.video, layer)

    def waiting_words(self) -> str:
        """Which recordings are put away while all share one script. Empty without any."""
        names = self.videos.waiting_recordings(self.video)
        if not names:
            return ""
        whose = " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))
        return (
            f"Kept, but not used while all share one script: the recording of {whose}. To use it "
            "again, open the Script step and choose “A script for each layer”."
        )

    def script(self, layer: str) -> str:
        """What the layer says, also when that is a part of the script for all."""
        if self.share_a_script:
            return script_of(self.videos.lines(self.video), layer)
        return self.library.script(layer)

    def extra_tags(self, layer: str) -> Sequence[Tag]:
        """The cameras, and the animations in the file of the layer's character."""
        return self._tags_with([layer])

    def all_extra_tags(self) -> Sequence[Tag]:
        """The cameras, and the animations of every character in the video."""
        return self._tags_with(self.library.names())

    def _tags_with(self, layers: Sequence[str]) -> Sequence[Tag]:
        characters = dict.fromkeys(self.choices.character(layer) for layer in layers)
        moves = (move for each in characters for move in self.characters.own_moves(each))
        return [*camera_tags(self._cameras.all), *own_tags(dict.fromkeys(moves))]
