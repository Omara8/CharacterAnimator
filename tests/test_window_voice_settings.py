"""The voice settings, without the voice engine and without making a sound."""

import os
from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtWidgets import QApplication, QLabel

from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_keeping import UsualVoice
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voices import VoiceOffer
from characteranimator.downloads.items import State
from characteranimator.voices.engine import Voice, VoiceError, VoiceModel
from characteranimator.voices.licences import licence_for
from characteranimator.window import get_here
from characteranimator.window.material import dialogs
from characteranimator.window.models_work import ModelWork
from characteranimator.window.voice_settings import VoiceSettingsCard
from characteranimator.window.voice_source_card import SAMPLE
from characteranimator.window.voice_speaking_card import ANOTHER
from fake_downloads import ITEMS, FakeDownloads

MODELS = [
    VoiceModel("omnivoice", "Omni", licence_for("omnivoice"), True, True, can_copy_voices=True),
    VoiceModel("kittentts", "Kitten", licence_for("kittentts"), True, can_copy_voices=False),
]
READY = VoiceOffer(MODELS, [Voice("mine", "My voice")])


class Now:
    """Does background work at once."""

    def run(self, work, then, failed):
        try:
            result = work()
        except VoiceError as error:
            failed(error)
        else:
            then(result)


class FakeVoices:
    answer = READY
    error = None

    def __init__(self, folder):
        self.library = VoiceLibrary(folder)
        self.tested = []

    def offer(self):
        return self.answer

    def test(self, voice):
        self.tested.append(voice)
        if self.error:
            raise self.error
        return Path("test.wav")


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def voices(tmp_path):
    return FakeVoices(tmp_path)


@pytest.fixture
def settings(tmp_path):
    return SettingsStore(tmp_path / "config.yaml")


@pytest.fixture
def downloads():
    return FakeDownloads(is_complete=True)


@pytest.fixture
def card(settings, voices, downloads, monkeypatch):
    monkeypatch.setattr(get_here, "VOICE", "voice")
    card = VoiceSettingsCard(UsualVoice(settings), voices, Now(), ModelWork(downloads, Now()))
    card.played = []
    monkeypatch.setattr(card._test._player, "play", card.played.append)
    card.look()
    return card


def pick(box, data):
    box.setCurrentIndex(box.findData(data))
    box.activated.emit(box.currentIndex())


def test_an_engine_that_did_not_start_can_be_tried_again(card, voices):
    voices.answer = VoiceOffer([], [], "The voice engine was not found. Install it.")
    card.look()
    said = [label.text() for label in card._program.findChildren(QLabel)]
    assert any(voices.answer.problem in words for words in said)
    assert card._choices.isHidden()
    voices.answer = READY
    card._program._retry.click()
    assert card._program.isHidden()
    assert not card._choices.isHidden()


def test_choosing_a_model_saves_it_and_shows_its_licence(card, settings):
    assert "Do not use its voice in videos that earn money" in card._model._licence.words
    pick(card._model._model, "kittentts")
    assert settings.value("voice.model") == "kittentts"
    assert "You may use this voice model's voice" in card._model._licence.words
    assert not card._source._own_voice.isHidden()
    assert card._source._source.isHidden()


def test_a_saved_voice_and_a_sound_file_never_stay_together(card, settings):
    pick(card._source._saved, "mine")
    card._source.use_sample(Path("me.wav"))
    card._source._sample_words.set_text("Hi there")
    card._source._sample_words.line.editingFinished.emit()
    voice = settings.effective().voice
    assert (voice.voice, voice.sample_text) == (None, "Hi there")
    assert not card._source._sample.isHidden()
    card._source.use_sample(Path("other.wav"))
    assert settings.value("voice.sample_text") is None
    pick(card._source._saved, "mine")
    voice = settings.effective().voice
    assert (voice.voice, voice.sample, voice.sample_text) == ("mine", None, None)


def test_one_of_the_users_voices_can_be_picked(card, voices, settings, tmp_path):
    sound = tmp_path / "deep.wav"
    sound.write_bytes(b"sound")
    voice = voices.library.add(sound, "Storyteller")
    card._source._voice._pick(voice.id)
    assert settings.value("voice.sample") == str(voice.file)
    assert card._source._voice.words == "Storyteller"
    assert card._source._sample_name.isHidden()


def test_a_sound_file_from_elsewhere_stays_chosen(card, settings, tmp_path):
    sound = tmp_path / "me.ogg"
    sound.write_bytes(b"sound")
    card._source._take(sound)
    assert settings.value("voice.sample") == str(sound)
    assert card._source._voice.words == "me.ogg"
    assert not card._source._sample_name.isHidden()
    sound.unlink()
    card.look()
    assert card._source._voice.words == "me (no longer here)"


def test_looking_at_the_sound_file_choice_changes_nothing(card, settings):
    pick(card._source._saved, "mine")
    card._source._source.picked.emit(SAMPLE)
    assert not card._source._sample.isHidden()
    assert settings.value("voice.voice") == "mine"


def test_language_speed_and_loudness_are_saved(card, settings, monkeypatch):
    monkeypatch.setattr(dialogs, "ask_text", lambda *_: "Swahili")
    pick(card._speaking._language, ANOTHER)
    assert card._speaking._language.currentText() == "Swahili"
    card._speaking._speed.setValue(25)
    pick(card._speaking._loudness, -12.0)
    voice = settings.effective().voice
    assert (voice.language, voice.speed, voice.loudness_lufs) == ("Swahili", 1.25, -12)


def test_asking_for_another_language_can_be_cancelled(card, settings, monkeypatch):
    monkeypatch.setattr(dialogs, "ask_text", lambda *_: None)
    pick(card._speaking._language, ANOTHER)
    assert card._speaking._language.currentText() == "English"
    assert settings.load() == {}


def test_long_model_names_are_shortened_unless_they_would_be_the_same(card, voices):
    names = {"a": "Omni (fast)", "b": "Omni (small)", "c": "Kitten (English, 8 voices)"}
    models = [VoiceModel(key, name, licence_for(key), True) for key, name in names.items()]
    voices.answer = VoiceOffer(models, [])
    card.look()
    box = card._model._model
    listed = [box.itemText(line) for line in range(1, box.count())]
    assert listed[:3] == ["Omni (fast)", "Omni (small)", "Kitten"]


def test_values_typed_by_hand_are_shown_and_kept(card, settings):
    settings.save({"voice": {"model": "gone", "voice": "lost", "loudness_lufs": -17}})
    card.look()
    assert card._model._model.currentText() == "gone (not installed)"
    assert "download it in the Models part" in card._model._licence.words
    assert card._source._saved.currentText() == "lost (no longer here)"
    assert card._speaking._loudness.currentText() == "Your own (-17)"
    assert not card._test._button.isEnabled()
    assert settings.effective().voice.model == "gone"


def test_a_test_uses_the_saved_choices_and_is_played(card, voices):
    pick(card._source._saved, "mine")
    card._test._button.click()
    assert voices.tested[0].voice == "mine"
    assert card.played == [Path("test.wav")]


def test_a_failed_test_says_why_and_can_be_repeated(card, voices):
    voices.error = VoiceError("No voice is chosen yet", "Choose one")
    card._test._button.click()
    assert card._test._message.words == "No voice is chosen yet. Choose one."
    assert card._test._button.isEnabled()
    assert not card.played


def test_without_saved_voices_only_a_sound_file_can_be_chosen(card, voices):
    voices.answer = VoiceOffer(MODELS, [])
    card.look()
    assert card._source._source.isHidden()
    assert card._source._saved_line.isHidden()
    assert not card._source._sample.isHidden()


def test_a_missing_voice_is_downloaded_right_there(card, voices, downloads):
    downloads.states = dict.fromkeys(downloads.states, State.MISSING)
    voices.answer = VoiceOffer([], [], "There is no voice engine.")
    card.look()
    card._get._work.refresh()
    assert not card._get.isHidden() and card._program.isHidden()
    assert card._get._names.text() == "FFMPEG, EARS, ENGINE, VOICE"
    voices.answer = READY
    card._get._get.click()
    assert downloads.asked == [("install", ("ffmpeg", "ears", "engine", "voice"))]
    card.look()
    assert card._get.isHidden() and not card._choices.isHidden()


def test_what_cannot_be_downloaded_here_is_said(card, voices, downloads, monkeypatch):
    nothing = [replace(each, download_bytes=0) for each in ITEMS]
    monkeypatch.setattr(downloads, "with_needs", lambda _ids: nothing)
    downloads.states["voice"] = State.MISSING
    voices.answer = VoiceOffer([], [])
    card.look()
    card._get._work.refresh()
    assert card._get._get.isHidden()
    assert "cannot be downloaded" in card._get._size.text()
