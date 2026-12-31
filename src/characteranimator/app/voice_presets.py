"""The voice presets a user can pick: the ready-made ones, and their own."""

from dataclasses import dataclass

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.sound.effects import NORMAL, READY_PRESETS, VoiceEffects, VoicePreset

SETTING = "voice_presets"


@dataclass(frozen=True)
class PresetEntry:
    id: str  # never changes, so videos, Live and hotkeys can refer to it
    name: str
    effects: VoiceEffects
    is_ready_made: bool
    is_changed: bool = False  # a ready-made one that the user tuned


class PresetLibrary:
    def __init__(self, settings: SettingsStore):
        self._settings = settings

    def all(self) -> list[PresetEntry]:
        """The ready-made ones first, then the user's own by name."""
        saved = self._saved()
        ready = [_entry(id, saved.get(id, preset)) for id, preset in READY_PRESETS.items()]
        own = [_entry(id, preset) for id, preset in saved.items() if id not in READY_PRESETS]
        return [*ready, *sorted(own, key=lambda preset: preset.name.casefold())]

    def get(self, preset_id: str) -> PresetEntry:
        for preset in self.all():
            if preset.id == preset_id:
                return preset
        raise AppError("This voice preset is no longer there", "Choose another one")

    def effects(self, preset_id: str | None) -> VoiceEffects:
        """None and `NORMAL` leave the voice as it is."""
        return VoiceEffects() if preset_id in (None, NORMAL) else self.get(preset_id).effects

    def create(self, name: str, effects: VoiceEffects | None = None) -> PresetEntry:
        saved = self._saved()
        number = 1
        while f"own {number}" in saved:
            number += 1
        preset = VoicePreset(name=self._free_name(name), effects=effects or VoiceEffects())
        self._save({**saved, f"own {number}": preset})
        return self.get(f"own {number}")

    def save_effects(self, preset_id: str, effects: VoiceEffects) -> None:
        preset = VoicePreset(name=self.get(preset_id).name, effects=effects)
        self._save({**self._saved(), preset_id: preset})

    def rename(self, preset_id: str, name: str) -> None:
        self._refuse_ready_made(preset_id)
        preset = self.get(preset_id)
        if name.strip() != preset.name:
            renamed = VoicePreset(name=self._free_name(name), effects=preset.effects)
            self._save({**self._saved(), preset_id: renamed})

    def back_to_original(self, preset_id: str) -> None:
        """Forgets what the user changed about a ready-made preset."""
        if preset_id not in READY_PRESETS:
            raise AppError("Only a ready-made preset has an original")
        self._forget(preset_id)

    def remove(self, preset_id: str) -> None:
        self._refuse_ready_made(preset_id)
        self.get(preset_id)
        self._forget(preset_id)

    def _forget(self, preset_id: str) -> None:
        self._save({id: preset for id, preset in self._saved().items() if id != preset_id})

    def _free_name(self, name: str) -> str:
        """`name`, with a number when another preset has it already."""
        wanted = name.strip()
        if not wanted:
            raise AppError("A preset needs a name")
        taken = {preset.name.casefold() for preset in self.all()}
        free, number = wanted, 2
        while free.casefold() in taken:
            free, number = f"{wanted} {number}", number + 1
        return free

    def _saved(self) -> dict[str, VoicePreset]:
        return self._settings.effective().voice_presets

    def _save(self, presets: dict[str, VoicePreset]) -> None:
        """The whole section is replaced, so that a removed preset is really gone."""
        settings = self._settings.load()
        kept = {id: preset.model_dump() for id, preset in presets.items()}
        self._settings.save({**settings, SETTING: kept})

    @staticmethod
    def _refuse_ready_made(preset_id: str) -> None:
        if preset_id in READY_PRESETS:
            raise AppError("A ready-made preset stays as it is called", "Copy it as your own")


def _entry(preset_id: str, preset: VoicePreset) -> PresetEntry:
    original = READY_PRESETS.get(preset_id)
    return PresetEntry(
        id=preset_id,
        name=preset.name,
        effects=preset.effects,
        is_ready_made=original is not None,
        is_changed=original is not None and preset != original,
    )
