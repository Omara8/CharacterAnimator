"""One open video with several characters: from its layers to making them."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel

from characteranimator.app.video_summary import finished_file
from characteranimator.window.each_layer import words_note
from characteranimator.window.layer_look import LayerLook
from characteranimator.window.layer_preview import LayerPreview
from characteranimator.window.layered_make_tab import LayeredMakeTab
from characteranimator.window.layered_needs import LayeredNeeds, LayerStep
from characteranimator.window.layered_script_tab import LayeredScriptTab
from characteranimator.window.layers_tab import LayersTab
from characteranimator.window.material import scheme
from characteranimator.window.material.scheme import Type
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.open_layers import OpenLayers
from characteranimator.window.shared_script_tab import spoken_length
from characteranimator.window.step_frame import LOOK, MAKE, PREVIEW, StepFrame

LAYERS, SCRIPT = LayerStep.LAYERS.value, LayerStep.SCRIPT.value
PILL_HEIGHT = 28


class LayeredPage(StepFrame):
    puppet_wanted = Signal()

    def __init__(
        self,
        layers: OpenLayers,
        needs: LayeredNeeds,
        who: LayersTab,
        script: LayeredScriptTab,
        look: LayerLook,
        preview: LayerPreview,
        make: LayeredMakeTab,
        needs_cards: list[NeedsCard],
    ):
        """`needs_cards` are those in `preview` and `make`: they lead back to a step."""
        self._layers = layers
        self._needs = needs
        self._script = script
        self._add = who.add
        pages = {LAYERS: who, SCRIPT: script, LOOK: look, PREVIEW: preview, MAKE: make}
        super().__init__(pages, beside_name=_pill("Several characters"), below=who.add)
        for part in (who, script, make):
            part.changed.connect(self._show_progress)
        who.puppet_wanted.connect(self.puppet_wanted)
        for part in (script, look, preview):
            part.layers_wanted.connect(lambda: self.show_tab(who))
        for needs_card in needs_cards:
            needs_card.step_wanted.connect(lambda step: self.show_tab(self._named[step.value]))

    def open_video(self, video: str) -> None:
        """Goes on where something is still missing."""
        self._save()
        self._layers.open(video)
        needs = self._needs.of_video()
        self.open_at(video, needs[0].step.value if needs else MAKE)

    def _save(self) -> None:
        self._script.save()

    def _show_progress(self) -> None:
        super()._show_progress()
        self._add.setVisible(self._step == LAYERS and bool(self._layers.library.names()))

    def _progress(self) -> tuple[set[str], str]:
        needs = self._needs.of_video()
        missing = {need.step.value for need in needs}
        done = {LAYERS, SCRIPT} - missing
        library = self._layers.library
        names = library.names()
        if names and all(finished_file(library.folder(name)) for name in names):
            done.add(MAKE)
        needed = next((need.words for need in needs if need.step.value == self._step), "")
        return done, needed or self._hint_for(self._step, names)

    def _hint_for(self, step: str, names: list[str]) -> str:
        if step == LAYERS:
            return "1 layer" if len(names) == 1 else f"{len(names)} layers"
        if step != SCRIPT:
            return ""
        if self._layers.share_a_script:
            return spoken_length(self._layers.videos.lines(self._layers.video))
        ready = sum(words_note(self._layers, name).is_ready for name in names)
        return f"{ready} of {len(names)} layers are ready"


def _pill(words: str) -> QLabel:
    label = QLabel(words)
    label.setFixedHeight(PILL_HEIGHT)
    label.setStyleSheet(
        f"QLabel {{ background: {scheme.SECONDARY_CONTAINER}; border: 0; padding: 0 12px; "
        f"color: {scheme.ON_SECONDARY_CONTAINER}; border-radius: {PILL_HEIGHT // 2}px; "
        f"font-size: {Type.LABEL_SMALL.pixels}px; font-weight: {Type.LABEL_SMALL.weight}; }}"
    )
    return label
