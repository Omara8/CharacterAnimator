import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.sound.effects import NORMAL, READY_PRESETS, VoiceEffects


@pytest.fixture
def presets(tmp_path):
    return PresetLibrary(SettingsStore(tmp_path / "config.yaml"))


def test_the_ready_made_ones_are_there_from_the_start(presets):
    assert [preset.id for preset in presets.all()] == list(READY_PRESETS)


def test_a_tuned_ready_made_one_goes_back_to_its_original(presets):
    presets.save_effects("giant", VoiceEffects(pitch=-9))
    assert presets.get("giant").is_changed
    presets.back_to_original("giant")
    assert presets.get("giant").effects == READY_PRESETS["giant"].effects


def test_an_own_one_can_be_made_renamed_and_removed(presets):
    own = presets.create("Giant", VoiceEffects(pitch=-7))
    assert own.name == "Giant 2"
    presets.rename(own.id, "On stage")
    assert presets.get(own.id).name == "On stage"
    presets.remove(own.id)
    assert len(presets.all()) == len(READY_PRESETS)


def test_a_ready_made_one_cannot_be_removed(presets):
    with pytest.raises(AppError, match="stays as it is called"):
        presets.remove("giant")


def test_no_preset_changes_nothing(presets):
    assert presets.effects(None).change_nothing
    assert presets.effects(NORMAL).change_nothing
