"""The Voice modulation screen: every voice preset, its sliders, and hearing what it does."""

from collections.abc import Callable

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.preset_uses import PresetUses
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_presets import PresetEntry, PresetLibrary
from characteranimator.sound.effects import READY_PRESETS, VoiceEffects
from characteranimator.window.folding import Notice
from characteranimator.window.live_preset import LivePreset
from characteranimator.window.material import dialogs
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.preset_card import PresetCard
from characteranimator.window.preset_list import PresetList
from characteranimator.window.theme import Tone
from characteranimator.window.try_card import TryCard
from characteranimator.window.try_sound import TrySound
from characteranimator.window.widgets import button, column, error_words, row, text

LIST_WIDTH = 290
MOST_PLACES = 8  # named in a question; more would not fit
SAVING = "A video that uses this preset only needs new sound, not new filming."


class ModulationPage(QWidget):
    """Changes that are not saved stay with their preset, also while another one is open."""

    def __init__(
        self,
        presets: PresetLibrary,
        uses: PresetUses,
        voices: VoiceLibrary,
        live: LivePreset,
        sound: TrySound,
        microphone: str | None,
    ):
        """`microphone` is the one to try first; None is the one Windows uses."""
        super().__init__()
        self._presets = presets
        self._uses = uses
        self._live = live
        self._sound = sound
        self._drafts: dict[str, VoiceEffects] = {}  # changes that are not saved, by preset
        self._list = PresetList()
        self._list.setMaximumWidth(LIST_WIDTH)
        self._list.picked.connect(self._open)
        self._list.new_wanted.connect(self._create)
        self._card = PresetCard()
        self._card.tuned.connect(self._tune)
        self._card.copy_wanted.connect(self._copy)
        self._card.rename_wanted.connect(self._rename)
        self._card.remove_wanted.connect(self._remove)
        self._try = TryCard(voices, sound, microphone)
        self._try.microphone_started.connect(lambda: live.ask_if_running(self._try.show_live))
        self._problem = Notice(Tone.BAD)
        self._undo = button("Undo changes", self._undo_changes, Look.TEXT)
        self._save = button("Save", self._save_changes, Look.FILLED)
        self._lay_out()
        self._preset: PresetEntry = presets.all()[0]
        self._refresh()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._attempt(self._refresh)

    def close_sound(self) -> None:
        """Give the microphone and the speakers back, for when the window goes."""
        self._sound.close()

    def _lay_out(self) -> None:
        end = row(text(SAVING, "muted", wrap=True), self._undo, self._save, gap=12)
        end.setStretch(0, 1)
        right = column(
            ScrollArea(column(self._card, self._try, None, gap=12)), self._problem, gap=12
        )
        right.setStretch(0, 1)
        right.addLayout(end)
        layout = row(self._list, gap=16)
        layout.addLayout(right)
        layout.setStretch(0, 1)
        layout.setStretch(1, 3)
        layout.setContentsMargins(24, 8, 24, 16)
        self.setLayout(layout)

    @property
    def _effects(self) -> VoiceEffects:
        return self._drafts.get(self._preset.id, self._preset.effects)

    def _open(self, preset_id: str) -> None:
        self._attempt(lambda: self._refresh(preset_id))
        self._list.choose(self._preset.id)  # also when the wanted one could not be opened

    def _refresh(self, preset_id: str | None = None) -> None:
        """Show what is saved now, with the open preset or another one. A lost one is replaced."""
        presets = {preset.id: preset for preset in self._presets.all()}
        wanted = preset_id or self._preset.id
        self._preset = presets.get(wanted) or next(iter(presets.values()))
        self._drafts = {
            id: effects
            for id, effects in self._drafts.items()
            if id in presets and effects != presets[id].effects
        }
        self._list.offer(list(presets.values()))
        self._list.choose(self._preset.id)
        self._card.show_preset(self._preset, self._effects)
        self._show_draft()

    def _show_draft(self) -> None:
        is_changed = self._preset.id in self._drafts
        self._list.mark_unsaved(self._drafts)
        self._undo.setEnabled(is_changed)
        self._save.setEnabled(is_changed)
        self._try.use(self._effects)

    def _tune(self, effects: VoiceEffects) -> None:
        if effects == self._preset.effects:
            self._drafts.pop(self._preset.id, None)
        else:
            self._drafts[self._preset.id] = effects
        self._show_draft()

    def _undo_changes(self) -> None:
        self._drafts.pop(self._preset.id)
        self._card.show_preset(self._preset, self._effects)
        self._show_draft()

    def _save_changes(self) -> None:
        preset_id, effects = self._preset.id, self._effects

        def save() -> None:
            original = READY_PRESETS.get(preset_id)
            if original and original.effects == effects:
                self._presets.back_to_original(preset_id)
            else:
                self._presets.save_effects(preset_id, effects)
            self._live.saved(preset_id)
            self._refresh()

        self._attempt(save)

    def _create(self) -> None:
        if name := dialogs.ask_text(self, "New preset", "Name", "Create"):
            self._attempt(lambda: self._refresh(self._presets.create(name).id))

    def _copy(self) -> None:
        """The copy takes the sliders as they are; the first one is then as it was saved."""
        source, effects = self._preset, self._effects
        name = dialogs.ask_text(self, "Copy as my own", "Name", "Copy", f"{source.name} copy")
        if not name:
            return

        def copy() -> None:
            made = self._presets.create(name, effects)
            self._drafts.pop(source.id, None)
            self._refresh(made.id)

        self._attempt(copy)

    def _rename(self) -> None:
        preset = self._preset
        name = dialogs.ask_text(self, "Rename the preset", "Name", "Rename", preset.name)
        if not name:
            return

        def rename() -> None:
            self._presets.rename(preset.id, name)
            self._refresh()

        self._attempt(rename)

    def _remove(self) -> None:
        self._attempt(self._ask_and_remove)

    def _ask_and_remove(self) -> None:
        preset = self._preset
        words = _removal_words(self._uses.places(preset.id))
        if dialogs.ask(self, f"Remove “{preset.name}”?", words, "Remove", danger=True):
            self._uses.forget(preset.id)
            self._presets.remove(preset.id)
            self._live.removed(preset.id)
            self._refresh()

    def _attempt(self, change: Callable[[], object]) -> None:
        self._problem.leave()
        try:
            change()
        except (AppError, OSError) as error:
            self._problem.say(error_words(error), Tone.BAD)


def _removal_words(places: list[str]) -> str:
    if not places:
        return "It is not used anywhere. This cannot be undone."
    named = places[:MOST_PLACES]
    if len(places) > MOST_PLACES:
        named.append(f"and {len(places) - MOST_PLACES} more")
    return (
        "It is used here:\n\n"
        + "\n".join(f"•  {place}" for place in named)
        + "\n\nAll of them go back to the normal voice, and its hotkeys are taken out. "
        "This cannot be undone."
    )
