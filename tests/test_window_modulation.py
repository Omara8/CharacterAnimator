"""The Voice modulation screen and the lists of presets, without making a sound."""

import os

import numpy as np
import pytest
import soundfile

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from characteranimator.app.errors import AppError
from characteranimator.app.preset_uses import PresetUses
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import VideoLibrary
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.service.client import NotRunning
from characteranimator.sound.effects import NORMAL, READY_PRESETS, VoiceEffects
from characteranimator.window.effect_sliders import (
    VOICE,
    loudness_words,
    pitch_words,
    size_words,
    strength_words,
)
from characteranimator.window.live_preset import LivePreset
from characteranimator.window.material import dialogs
from characteranimator.window.modulation_page import ModulationPage
from characteranimator.window.preset_list import (
    CUSTOM,
    DEFAULT,
    GONE_WORDS,
    REGULAR,
    PresetChoice,
)
from characteranimator.window.try_card import AFTER, BEFORE, LIVE_TOO, MICROPHONE

GIANT = READY_PRESETS["giant"].effects
PITCH = VOICE[0]


class Now:
    """Does background work at once."""

    def run(self, work, then, _failed):
        then(work())


class FakeSound(QObject):
    pictured = Signal(object)
    moved = Signal(float)
    heard = Signal(float)
    ended = Signal(str)

    def __init__(self):
        super().__init__()
        self.playing = None
        self.effects = None

    def play(self, file, effects):
        self.playing, self.effects = file.name, effects

    def hear_microphone(self, name, effects):
        self.playing, self.effects = name or MICROPHONE, effects

    def change(self, effects):
        self.effects = effects

    def stop(self):
        self.playing = None


class FakeClient:
    """A live character that speaks with `preset`; None while it does not run."""

    preset = None

    def is_running(self):
        return self.preset is not None

    def state(self):
        if self.preset is None:
            raise NotRunning
        return self

    def use_preset(self, preset_id):
        self.preset = preset_id
        self.was_asked = True


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def settings(tmp_path):
    return SettingsStore(tmp_path / "config.yaml")


@pytest.fixture
def presets(settings):
    return PresetLibrary(settings)


@pytest.fixture
def videos(tmp_path):
    return VideoLibrary(tmp_path / "videos", lambda _folder: [])


@pytest.fixture
def sound():
    return FakeSound()


@pytest.fixture
def client():
    return FakeClient()


@pytest.fixture
def page(tmp_path, settings, presets, videos, sound, client):
    (tmp_path / "voices").mkdir()
    soundfile.write(tmp_path / "voices" / "ada.wav", np.zeros(100), 8000)
    page = ModulationPage(
        presets,
        PresetUses(settings, videos),
        VoiceLibrary(tmp_path),
        LivePreset(client, Now()),
        sound,
        None,
    )
    page.show()
    yield page
    page.close()


def move_pitch(page, semitones):
    page._card._sliders._sliders[PITCH].setValue(round(semitones / PITCH.step))


def answer(monkeypatch, name):
    monkeypatch.setattr(dialogs, "ask_text", lambda *_words: name)


def test_values_are_told_in_plain_words():
    assert [pitch_words(value) for value in (-1, 0, 2.5)] == [
        "-1 semitone",
        "Normal",
        "+2.5 semitones",
    ]
    assert [size_words(value) for value in (-0.3, 0, 0.25)] == [
        "30% smaller",
        "Normal",
        "25% larger",
    ]
    assert [loudness_words(value) for value in (4, -2)] == ["+4 dB", "-2 dB"]
    assert [strength_words(value) for value in (0, 0.1)] == ["Off", "10%"]


def test_showing_a_preset_changes_nothing_about_it(page):
    for preset_id in READY_PRESETS:
        page._open(preset_id)
    assert not page._drafts
    assert not page._save.isEnabled()


def test_changes_stay_with_their_preset_until_they_are_saved(page, presets):
    move_pitch(page, -9)
    page._open("deep")
    assert not page._save.isEnabled()
    page.hide()
    page.show()
    page._open("giant")
    assert page._save.isEnabled()
    assert presets.get("giant").effects == GIANT
    page._save.click()
    assert presets.get("giant").effects.pitch == -9
    assert not page._save.isEnabled()


def test_changes_can_be_undone(page):
    move_pitch(page, -9)
    page._undo.click()
    assert page._effects == GIANT
    assert page._card._sliders._sliders[PITCH].amount == GIANT.pitch
    assert not page._drafts


def test_back_to_the_original_counts_once_it_is_saved(page, presets):
    move_pitch(page, -9)
    page._save.click()
    page._card._back.click()
    assert presets.get("giant").is_changed
    page._save.click()
    assert not presets.get("giant").is_changed
    assert not page._card._back.isEnabled()


def test_a_copy_takes_the_changes_with_it(page, presets, monkeypatch):
    move_pitch(page, -9)
    answer(monkeypatch, "On stage")
    page._copy()
    assert page._preset.name == "On stage"
    assert presets.get(page._preset.id).effects.pitch == -9
    assert presets.get("giant").effects == GIANT
    assert not page._drafts


def test_a_preset_is_made_renamed_and_removed(page, presets, monkeypatch):
    answer(monkeypatch, "Mine")
    page._create()
    made = page._preset.id
    assert presets.get(made).effects.change_nothing
    answer(monkeypatch, "Yours")
    page._rename()
    assert page._preset.name == "Yours"
    monkeypatch.setattr(dialogs, "ask", lambda *_words, **_kind: True)
    page._remove()
    assert len(presets.all()) == len(READY_PRESETS)
    assert page._preset.id == "giant"


def test_removing_says_first_where_a_preset_is_used(page, presets, videos, client, monkeypatch):
    made = presets.create("Mine").id
    videos.create("clip")
    videos.set_overrides("clip", {"sound": {"preset": made}})
    client.preset = made
    questions, agreed = [], False

    def ask(_parent, _title, words, _yes, danger):
        questions.append((words, danger))
        return agreed

    monkeypatch.setattr(dialogs, "ask", ask)
    page._open(made)
    page._remove()
    assert "Video “clip”" in questions[0][0]
    assert presets.get(made)
    agreed = True
    page._remove()
    assert videos.details("clip").overrides["sound"]["preset"] == NORMAL
    assert client.preset == NORMAL
    with pytest.raises(AppError):
        presets.get(made)


def test_a_running_live_character_hears_saved_changes_only_of_its_own_preset(page, client):
    client.preset = "deep"
    move_pitch(page, -9)
    page._save.click()
    assert not hasattr(client, "was_asked")
    client.preset = "giant"
    move_pitch(page, -8)
    page._save.click()
    assert client.was_asked


def test_sliders_are_heard_while_a_voice_plays(page, sound):
    page._try._play.click()
    assert sound.playing == "ada.wav"
    move_pitch(page, -9)
    assert sound.effects.pitch == -9
    page._try._sides.picked.emit(BEFORE)
    assert sound.effects == VoiceEffects()
    page._open("deep")
    assert sound.effects == READY_PRESETS["deep"].effects
    assert page._try._heard == AFTER


def test_leaving_the_page_ends_the_sound(page, sound):
    page._try._play.click()
    page.hide()
    assert sound.playing is None
    assert page._try._play.text() == "Play"


def test_the_microphone_opens_only_on_a_click(page, sound, client):
    client.preset = "giant"
    page._try._sources.picked.emit(MICROPHONE)
    assert sound.playing is None
    page._try._play.click()
    assert sound.playing == MICROPHONE
    assert LIVE_TOO in page._try._note.text()


def test_a_refused_microphone_says_why_and_can_be_tried_again(page, sound):
    page._try._sources.picked.emit(MICROPHONE)
    page._try._play.click()
    sound.ended.emit("There is no microphone. Connect one, then try again.")
    assert "no microphone" in page._try._problem.words
    assert page._try._play.text() == "Hear myself"
    page._try._play.click()
    assert sound.playing == MICROPHONE


def test_a_choice_offers_the_normal_voice_first(presets):
    choice, told = PresetChoice(presets), []
    choice.picked.connect(told.append)
    assert choice.currentData() == NORMAL
    choice.choose("robot")
    assert choice.currentText() == "Robot"
    assert told == []
    normal = choice.findData(NORMAL)
    choice.setCurrentIndex(normal)
    choice.activated.emit(normal)
    assert told == [NORMAL]


def test_a_choice_groups_the_voices_under_headings_that_cannot_be_chosen(presets):
    choice = PresetChoice(presets)

    def headings():
        lines = range(choice.count())
        return [choice.itemText(at) for at in lines if not choice.model().item(at).isEnabled()]

    assert headings() == [REGULAR, DEFAULT]
    presets.create("Mine")
    choice.refresh()
    assert headings() == [REGULAR, CUSTOM, DEFAULT]
    lines = [choice.itemText(at) for at in range(choice.count())]
    assert lines[2:5] == [CUSTOM, "Mine", DEFAULT]
    assert len(lines) == 5 + len(READY_PRESETS)


def test_a_choice_keeps_up_with_the_presets(presets):
    choice = PresetChoice(presets)
    made = presets.create("Mine").id
    choice.refresh()
    choice.choose(made)
    presets.rename(made, "Yours")
    choice.refresh()
    assert choice.currentText() == "Yours"
    presets.remove(made)
    choice.refresh()
    assert choice.currentText() == GONE_WORDS
