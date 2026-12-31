"""Videos with several characters: one layer for each, with one script for all or one for each."""

import hashlib
import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Literal

from characteranimator.app.files import read_text
from characteranimator.app.json_file import read_json, write_json
from characteranimator.app.layer_files import LayerFiles, copy_layer_files
from characteranimator.app.layers import Layers
from characteranimator.app.settings_model import value_at, with_value
from characteranimator.app.shared_script import (
    Line,
    have_cues,
    read_lines,
    rename_speaker,
    script_of,
)
from characteranimator.app.stage_status import StageStatus, one_status, starting_over
from characteranimator.app.video_file import (
    LAYERS_FOLDER,
    SCRIPT_FILE,
    VIDEO_FILE,
    VideoDetails,
    read_details,
    write_details,
)
from characteranimator.app.videos import StatusReader, Video, VideoLibrary
from characteranimator.script import spoken_words

Writing = Literal["together", "apart"]

SOUND_INSIDE = "sound.inside"
# A layer is made to lie over others, and all of them start with their sound.
NEW_LAYER_LOOK = {"performance": {"background": "transparent", "walk_in": False}}
NO_BRACKETS = str.maketrans("[]", "()")  # they would end a cue that has the name in it


class LayerDetails(VideoDetails):
    number: int = 1  # tells layers with the same character apart: Ada, Ada 2


class LayeredVideos:
    def __init__(
        self,
        videos: VideoLibrary,
        read_status: StatusReader,
        name_of: Callable[[str], str] = lambda character: character,
    ):
        """`read_status` is for the folder of a layer; `name_of` a character's name by its id."""
        self._videos = videos
        self._read_status = read_status
        self._name_of = name_of

    def create(self, name: str, characters: list[str] | None = None) -> Video:
        """Start a video with a layer for each of the characters."""
        video = self._videos.create(name)
        write_details(video.folder, VideoDetails(kind="layered"))
        for character in characters or []:
            self.add_layer(video.name, character)
        return self._videos.get(video.name)

    def duplicate(self, video: str) -> Video:
        """A new video with the same layers, scripts and choices, not yet made."""
        copy = self._videos.duplicate(video)
        layers = self.layers(video)
        for layer in layers.names():
            copy_layer_files(layers.folder(layer), copy.folder / LAYERS_FOLDER / layer)
        return self._videos.get(copy.name)

    def is_layered(self, video: str) -> bool:
        return self._videos.details(video).kind == "layered"

    def folder(self, video: str) -> Path:
        return self._videos.folder(video)

    # --- its layers --------------------------------------------------------------------------

    def layers(self, video: str) -> Layers:
        return self._layers_in(self._videos.folder(video))

    def add_layer(self, video: str, character: str) -> Video:
        """A layer at the end. Its sound is inside the video file when that is so for the others."""
        layers, inside = self.layers(video), self.sound_inside(video)
        layer = layers.create(character, character)
        layers.set_overrides(layer.name, with_value(NEW_LAYER_LOOK, SOUND_INSIDE, bool(inside)))
        self._number(video, layer.name)
        layers.put_in_order(layers.names())
        return layers.get(layer.name)

    def copy_layer(self, video: str, layer: str) -> Video:
        """A layer like this one, right after it, not yet made."""
        layers = self.layers(video)
        order = layers.names()
        source = layers.folder(layer)
        copy = layers.create(layer)
        copy_layer_files(source, copy.folder)
        self._number(video, copy.name)
        order.insert(order.index(layer) + 1, copy.name)
        layers.put_in_order(order)
        return layers.get(copy.name)

    def remove_layer(self, video: str, layer: str) -> Path:
        """Move the layer to the trash. Its lines stay in the shared script, which then says that
        nobody has their name. Returns where the layer went."""
        layers = self.layers(video)
        removed = layers.remove(layer)
        layers.put_in_order(layers.names())
        return removed

    def choose_character(self, video: str, layer: str, character: str) -> None:
        """Another character for a layer, who takes over its lines in the shared script."""
        old_name = self.speaker_names(video)[layer]
        self.layers(video).choose_character(layer, character)
        self._number(video, layer)
        new_name = self.speaker_names(video)[layer]
        script = self._videos.script(video)
        self._videos.save_script(video, rename_speaker(script, old_name, new_name))

    def speaker_names(self, video: str) -> dict[str, str]:
        """The name of each layer in the shared script, by the layer's id, in their order.

        It is the name of the character. Another layer with the same one has a number, and keeps
        it when layers are moved or removed.
        """
        return self._names_in(self._videos.folder(video))

    # --- its script --------------------------------------------------------------------------

    def lines(self, video: str) -> list[Line]:
        """What is said in the shared script, each line with its problem if it has one."""
        return self._lines_in(self._videos.folder(video))

    def writing(self, video: str) -> Writing:
        return self._videos.details(video).writing

    def set_writing(self, video: str, writing: Writing) -> None:
        """One script for all layers, or one for each. The scripts and recordings of the other way
        are kept, and are there again when the user goes back."""
        folder = self._videos.folder(video)
        details = read_details(folder)
        if details.writing == writing:
            return
        layers = self.layers(video)
        for layer in layers.names():
            files = LayerFiles(layers.folder(layer))
            if writing == "together":
                files.park()
            else:
                files.bring_back()
        write_details(folder, details.model_copy(update={"writing": writing}))

    def part_of(self, video_folder: Path, layer: str) -> str:
        """Tells apart the states of the shared script that make a difference for one layer.

        With cues, the words and voices of everybody decide when this layer speaks.
        """
        lines = self._lines_in(video_folder)
        part: list = [script_of(lines, layer)]
        if have_cues(lines) and part[0]:
            part += [[line.layer, spoken_words(line.text), *_cue_of(line)] for line in lines]
            part.append(self._voices_in(video_folder))
        return hashlib.sha256(json.dumps(part).encode("utf-8")).hexdigest()

    def own_recording(self, video: str, layer: str) -> Path | None:
        """The recording the user gave a layer, not a sound that was made from the script."""
        return LayerFiles(self.layers(video).folder(layer)).own_recording()

    def waiting_recordings(self, video: str) -> list[str]:
        """The names of the layers whose recording is put away while all share one script."""
        layers = self.layers(video)
        return [
            name
            for layer, name in self.speaker_names(video).items()
            if LayerFiles(layers.folder(layer)).has_waiting_recording
        ]

    def recordings_with_cues(self, video: str) -> dict[str, str]:
        """The layers whose lines cannot be moved by the cues in the shared script, each with the
        reason in plain words: a finished recording speaks them."""
        lines, names = self.lines(video), self.speaker_names(video)
        if not have_cues(lines):
            return {}
        return {
            layer: f"{name} uses a finished recording, which timing cues cannot move."
            for layer, name in names.items()
            if any(line.layer == layer for line in lines) and self.own_recording(video, layer)
        }

    # --- its sound ---------------------------------------------------------------------------

    def sound_inside(self, video: str) -> bool | None:
        """Whether the video files of the layers have the sound in them. None when they differ."""
        layers = self.layers(video)
        found = {
            bool(value_at(layers.details(layer).overrides, SOUND_INSIDE))
            for layer in layers.names()
        }
        if len(found) > 1:
            return None
        return found.pop() if found else False

    def set_sound_inside(self, video: str, inside: bool) -> None:
        layers = self.layers(video)
        for layer in layers.names():
            own = layers.details(layer).overrides
            layers.set_overrides(layer, with_value(own, SOUND_INSIDE, inside))

    # --- how far it is -----------------------------------------------------------------------

    def stages(self, video_folder: Path) -> list[StageStatus]:
        """How far a video with several characters is: one status for each layer, by its name."""
        names = self._names_in(video_folder)
        return [
            one_status(names[layer.name], layer.stages, layer.problem)
            for layer in self._layers_in(video_folder).all()
        ]

    def _layer_stages(self, layer_folder: Path) -> list[StageStatus]:
        stages = self._read_status(layer_folder)
        video_folder = layer_folder.parent.parent
        if read_details(video_folder).writing == "apart":
            return stages
        if LayerFiles(layer_folder).made_part == self.part_of(video_folder, layer_folder.name):
            return stages
        return starting_over(stages, "the script or a voice changed")

    # --- by folder ---------------------------------------------------------------------------

    def _layers_in(self, video_folder: Path) -> Layers:
        return Layers(video_folder, self._layer_stages)

    def _lines_in(self, video_folder: Path) -> list[Line]:
        script = video_folder / SCRIPT_FILE
        text = read_text(script) if script.is_file() else ""
        return read_lines(text, self._names_in(video_folder))

    def _names_in(self, video_folder: Path, without: str = "") -> dict[str, str]:
        names: dict[str, str] = {}
        for layer, own in self._details_in(video_folder).items():
            if layer == without:
                continue
            name, number = self._character_name(layer, own), own.number
            while _numbered(name, number) in names.values():
                number += 1
            names[layer] = _numbered(name, number)
        return names

    def _number(self, video: str, layer: str) -> None:
        """Give a layer the lowest number that makes its name differ from all others."""
        folder = self._videos.folder(video)
        own = self._details_in(folder)[layer]
        taken = self._names_in(folder, without=layer).values()
        name, number = self._character_name(layer, own), 1
        while _numbered(name, number) in taken:
            number += 1
        numbered = own.model_copy(update={"number": number})
        write_json(folder / LAYERS_FOLDER / layer / VIDEO_FILE, numbered)

    def _character_name(self, layer: str, details: LayerDetails) -> str:
        name = self._name_of(details.character) if details.character else layer
        return " ".join(name.translate(NO_BRACKETS).split())

    def _details_in(self, video_folder: Path) -> Mapping[str, LayerDetails]:
        layers = self._layers_in(video_folder)
        return {
            name: read_json(layers.folder(name) / VIDEO_FILE, LayerDetails)
            for name in layers.names()
        }

    def _voices_in(self, video_folder: Path) -> list:
        """What decides how each layer sounds."""
        return [
            [layer, details.character, details.overrides.get("voice")]
            for layer, details in self._details_in(video_folder).items()
        ]


def _numbered(name: str, number: int) -> str:
    return name if number == 1 else f"{name} {number}"


def _cue_of(line: Line) -> list:
    return [line.turn.bond.value, line.turn.partner, line.turn.pause]
