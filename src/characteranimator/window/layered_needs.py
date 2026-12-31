"""What a video with several characters still needs before it can be made."""

from collections.abc import Callable
from enum import Enum

from characteranimator.ai_folder import AiFolder
from characteranimator.app.video_needs import Need, Step, VideoNeeds
from characteranimator.window.open_layers import OpenLayers


class LayerStep(Enum):
    """The steps of such a video that can miss something."""

    LAYERS = "Layers"
    SCRIPT = "Script"


class LayeredNeeds:
    """Speaks about the video that is open in `layers`."""

    def __init__(self, layers: OpenLayers, find_ai_folder: Callable[[], AiFolder]):
        self._layers = layers
        self._find_ai_folder = find_ai_folder

    def of_video(self) -> list[Need]:
        names = self._names()
        if not names:
            return [Need(LayerStep.LAYERS, "Add a layer for each character.")]
        shared = self._of_shared_script()
        own = [need for layer in names for need in self._of_layer_alone(layer, names[layer])]
        return _with_shared(shared, own)

    def of_layer(self, layer: str) -> list[Need]:
        """The script for all has to be right for each layer. Nothing for one that is gone."""
        names = self._names()
        if layer not in names:
            return []
        own = self._of_layer_alone(layer, names[layer])
        return _with_shared(self._of_shared_script(), own)

    def _names(self) -> dict[str, str]:
        return self._layers.videos.speaker_names(self._layers.video)

    def _of_shared_script(self) -> list[Need]:
        videos, video = self._layers.videos, self._layers.video
        if not self._layers.share_a_script:
            return []
        lines = videos.lines(video)
        if not lines:
            return [Need(LayerStep.SCRIPT, "Write what your characters say.")]
        wrong = next((line for line in lines if line.problem), None)
        if wrong:
            return [Need(LayerStep.SCRIPT, f"Line {wrong.number}: {wrong.problem}")]
        return [
            Need(LayerStep.LAYERS, f"{words} Choose a voice instead, or remove the cues.")
            for words in videos.recordings_with_cues(video).values()
        ]

    def _of_layer_alone(self, layer: str, name: str) -> list[Need]:
        layers = self._layers
        needs = VideoNeeds(layers, layers.choices, layers.characters, self._find_ai_folder)
        return [
            Need(LayerStep.SCRIPT, self._silent_words(name))
            if need.step is Step.SCRIPT
            else Need(LayerStep.LAYERS, f"{name}: {need.words}")
            for need in needs.of(layer)
        ]

    def _silent_words(self, name: str) -> str:
        if self._layers.share_a_script:
            return f"{name} says nothing in the script. Write a line, or remove the layer."
        return f"Nothing is written for {name} yet."


def _with_shared(shared: list[Need], own: list[Need]) -> list[Need]:
    """What is wrong with the script for all is said once, not again for each layer."""
    is_wrong = any(need.step is LayerStep.SCRIPT for need in shared)
    return [*shared, *(n for n in own if not (is_wrong and n.step is LayerStep.SCRIPT))]
