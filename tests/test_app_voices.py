import numpy as np
import pytest
import soundfile

from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voices import TEST_SENTENCE, VoiceService
from characteranimator.config import PROJECT_ROOT, VoiceSettings
from characteranimator.voices.engine import (
    Speech,
    Voice,
    VoiceEngine,
    VoiceError,
    VoiceModel,
    VoiceProgramNotRunning,
)
from characteranimator.voices.licences import licence_for

RATE = 24000


class FakeEngine(VoiceEngine):
    def __init__(self, running=True):
        self.running = running
        self.spoken = []

    def list_models(self):
        if not self.running:
            raise VoiceProgramNotRunning("The voice engine was not found", "Install it")
        return [
            VoiceModel("omnivoice", "Omni", licence_for("omnivoice"), True, is_default=True),
            VoiceModel("kittentts", "Kitten", licence_for("kittentts"), False, note="no files"),
        ]

    def list_voices(self):
        return [Voice("mine", "My voice")]

    def speak(self, text, request):
        self.spoken.append((text, request.voice))
        return Speech(0.3 * np.sin(np.arange(2 * RATE) / 20), RATE)


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setattr("characteranimator.core.temporary.gettempdir", lambda: str(tmp_path))
    engine = FakeEngine()
    return VoiceService(engine, SettingsStore(tmp_path / "config.yaml"), PROJECT_ROOT), engine


def test_only_models_that_can_speak_now_are_offered(service):
    offer = service[0].offer()
    assert [model.id for model in offer.models] == ["omnivoice"]
    assert offer.voices == [Voice("mine", "My voice")]
    assert not offer.problem


def test_a_closed_program_is_a_state_and_not_an_error(service):
    voices, engine = service
    engine.running = False
    offer = voices.offer()
    assert (offer.models, offer.voices) == ([], [])
    assert offer.problem == "The voice engine was not found. Install it."


def test_a_test_speaks_one_sentence_into_a_playable_file(service):
    voices, engine = service
    file = voices.test(VoiceSettings(voice="mine"))
    assert engine.spoken == [(TEST_SENTENCE, "mine")]
    assert soundfile.info(file).duration > 1


def test_a_test_never_speaks_with_a_model_that_is_not_here(service):
    voices, engine = service
    with pytest.raises(VoiceError, match="not ready"):
        voices.test(VoiceSettings(model="kittentts"))
    assert not engine.spoken
