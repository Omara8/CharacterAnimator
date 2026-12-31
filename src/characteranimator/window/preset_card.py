"""One voice preset: its name, what can be done with it, and its sliders."""

from PySide6.QtCore import Signal

from characteranimator.app.voice_presets import PresetEntry
from characteranimator.sound.effects import READY_PRESETS, VoiceEffects
from characteranimator.window.effect_sliders import EffectSliders
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.scheme import Type
from characteranimator.window.short_text import ShortText
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row


class PresetCard(Card):
    tuned = Signal(object)  # the VoiceEffects as they are now, at every movement
    copy_wanted = Signal()
    rename_wanted = Signal()
    remove_wanted = Signal()

    def __init__(self):
        super().__init__(column(gap=8))
        self._original: VoiceEffects | None = None  # of a ready-made preset
        self._name = ShortText("", Type.TITLE_LARGE)
        self._kind = StatusChip("Ready-made", Tone.QUIET)
        self._back = button("Back to the original", self._go_back, Look.TEXT, Drawing.UNDO)
        self._rename = button("Rename", self.rename_wanted.emit, Look.TEXT, Drawing.PENCIL)
        self._remove = button("Remove", self.remove_wanted.emit, Look.TEXT, Drawing.TRASH)
        copy = button("Copy as my own", self.copy_wanted.emit, Look.TEXT, Drawing.COPY)
        self._sliders = EffectSliders()
        self._sliders.tuned.connect(self._tell)
        top = row(self._name, self._kind, None, copy, self._back, self._rename, self._remove, gap=8)
        self.layout().addLayout(top)
        self.layout().addWidget(self._sliders)

    def show_preset(self, preset: PresetEntry, effects: VoiceEffects) -> None:
        """`effects` can differ from the saved ones of the preset."""
        self._original = READY_PRESETS[preset.id].effects if preset.is_ready_made else None
        self._name.set_words(preset.name)
        for part in (self._kind, self._back):
            part.setVisible(preset.is_ready_made)
        for part in (self._rename, self._remove):
            part.setVisible(not preset.is_ready_made)
        self._sliders.show_effects(effects)
        self._back.setEnabled(effects != self._original)

    def _go_back(self) -> None:
        self._sliders.show_effects(self._original)
        self._tell(self._original)

    def _tell(self, effects: VoiceEffects) -> None:
        self._back.setEnabled(effects != self._original)
        self.tuned.emit(effects)
