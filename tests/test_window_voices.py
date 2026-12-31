"""The Voices screen and the lists of voices, without making a sound."""

import os
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.deleted_voices import DeletedVoices
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import VideoLibrary
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_use import VoiceUse
from characteranimator.window import voice_adding, voice_choice, voice_menu, voices_page
from characteranimator.window.default_voice_choice import DefaultVoiceChoice
from characteranimator.window.material import dialogs
from characteranimator.window.voice_choice import NONE_CHOSEN, VoiceChoice
from characteranimator.window.voices_page import VoicesPage


class Signal:
    """Enough of a signal for a player that is not one of Qt's."""

    def __init__(self):
        self._listeners = []

    def connect(self, listener):
        self._listeners.append(listener)

    def emit(self, *values):
        for listener in self._listeners:
            listener(*values)


class SilentPlayer:
    def __init__(self, _owner):
        self.changed, self.moved = Signal(), Signal()
        self.file = None

    def is_playing(self, file):
        return file is not None and file == self.file

    def toggle(self, file):
        self.file = None if file == self.file else file
        self.changed.emit()

    def stop(self):
        self.file = None
        self.changed.emit()


class Now:
    """Does background work at once."""

    def run(self, work, then, _failed):
        then(work())


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def silent(monkeypatch):
    for place in (voice_menu, voices_page):
        monkeypatch.setattr(place, "SoundPlayer", SilentPlayer)


def sound_file(path, seconds=6):
    soundfile.write(path, 0.3 * np.sin(np.arange(seconds * 8000) / 5), 8000)
    return path


@pytest.fixture
def voices(tmp_path):
    library = VoiceLibrary(tmp_path)
    for file, name in (("deep.wav", "Deep storyteller"), ("me.wav", "My voice")):
        library.add(sound_file(tmp_path / file), name)
    return library


@pytest.fixture
def characters(tmp_path):
    library = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _: []})
    glb = tmp_path / "someone.glb"
    glb.write_bytes(b"glTF")
    for name in ("Alex", "Robin"):
        library.add_model(glb, name)
    library.choose_voice("Robin", "deep.wav")
    return library


@pytest.fixture
def world(tmp_path, voices, characters):
    videos = VideoLibrary(tmp_path / "videos", lambda _: [])
    settings = SettingsStore(tmp_path / "config.yaml")
    jobs = SimpleNamespace(is_busy_with=lambda _video: False)
    use = VoiceUse(voices, characters, videos, settings, jobs)
    page = VoicesPage(voices, DeletedVoices(tmp_path), use, Now())
    page.refresh()
    return SimpleNamespace(page=page, voices=voices, videos=videos, folder=tmp_path, use=use)


def names(voices):
    return [voice.name for voice in voices.all()]


def menu_of(choice, voices):
    """The lines of the list, without opening it."""
    menu = choice._menu(voices.all())
    return menu, {line.entry.words: line for line in menu.lines}


def test_the_default_voice_is_picked_until_another_one_is(voices):
    choice, picked = VoiceChoice(voices), []
    choice.picked.connect(picked.append)
    assert choice.words == NONE_CHOSEN
    choice.show_voice(None, "deep.wav", "Robin's default voice")
    assert choice.words == "Deep storyteller"
    _menu, lines = menu_of(choice, voices)
    assert lines["Deep storyteller"].entry.is_chosen
    assert lines["Deep storyteller"].entry.note == "Robin's default voice"
    lines["My voice"].pressed.emit()
    assert picked == ["me.wav"]
    assert choice.words == "My voice"


def test_a_changed_name_or_a_missing_voice_shows_when_looked_at_again(voices):
    choice = VoiceChoice(voices)
    choice.show_voice("me.wav")
    voices.rename("me.wav", "Me")
    choice.refresh()
    assert choice.words == "Me"
    voices.remove("me.wav")
    choice.refresh()
    assert choice.words == "me (no longer here)"


def test_a_voice_can_be_heard_without_picking_it(voices):
    choice, picked = VoiceChoice(voices), []
    choice.picked.connect(picked.append)
    menu, lines = menu_of(choice, voices)
    lines["My voice"].play.click()
    assert menu._player.file == voices.get("me.wav").file
    assert picked == []


def test_a_finished_recording_takes_the_place_of_a_voice(voices, tmp_path, monkeypatch):
    choice, picked = VoiceChoice(voices), []
    choice.recording_picked.connect(picked.append)
    monkeypatch.setattr(voice_choice, "choose_file", lambda *_: tmp_path / "talk.wav")
    _menu, lines = menu_of(choice, voices)
    lines["Use a finished recording (.wav)…"].pressed.emit()
    assert picked == [tmp_path / "talk.wav"]
    choice.show_voice("me.wav")
    choice.show_recording("talk.wav")
    assert choice.words == "talk.wav"
    _menu, lines = menu_of(choice, voices)
    chosen = [words for words, line in lines.items() if line.entry.is_chosen]
    assert chosen == ["Use a finished recording (.wav)…"]


def test_a_voice_added_in_a_list_is_picked_there(voices, tmp_path, monkeypatch):
    choice, news = VoiceChoice(voices, recordings=False), []
    choice.voice_added.connect(lambda id: news.append(("added", id)))
    choice.picked.connect(lambda id: news.append(("picked", id)))
    new = sound_file(tmp_path / "wizard.wav")
    monkeypatch.setattr(voice_adding, "choose_file", lambda *_: new)
    monkeypatch.setattr(dialogs, "ask_text", lambda *_: "Old wizard")
    _menu, lines = menu_of(choice, voices)
    assert list(lines) == ["Deep storyteller", "My voice", "Add a new voice…"]
    lines["Add a new voice…"].pressed.emit()
    assert news == [("added", "wizard.wav"), ("picked", "wizard.wav")]
    assert choice.words == "Old wizard"


def test_a_voice_that_is_too_long_is_refused_with_the_reason(voices, tmp_path, monkeypatch):
    told = []
    monkeypatch.setattr(dialogs, "tell", lambda *words: told.append(words[-1]))
    assert voice_adding.ask_new_voice(None, voices, sound_file(tmp_path / "long.wav", 40)) is None
    assert "40 seconds long" in told[0]
    assert len(voices.all()) == 2


def test_the_arrow_keys_go_through_the_list(voices):
    choice = VoiceChoice(voices)
    menu, _lines = menu_of(choice, voices)
    menu.open_at(QRect(10, 10, 300, 40))
    went = []
    menu._go_to = lambda line, _reason: went.append(menu.lines.index(line))
    QTest.keyClick(menu.lines[0], Qt.Key.Key_Down)
    QTest.keyClick(menu.lines[0], Qt.Key.Key_Up)
    assert went == [1, len(menu.lines) - 1]
    menu.close()


def test_a_release_without_a_press_picks_nothing(voices):
    choice, picked = VoiceChoice(voices), []
    choice.picked.connect(picked.append)
    _menu, lines = menu_of(choice, voices)
    QTest.mouseRelease(lines["My voice"], Qt.MouseButton.LeftButton)
    assert picked == []
    QTest.mouseClick(lines["My voice"], Qt.MouseButton.LeftButton)
    assert picked == ["me.wav"]


def test_the_list_of_a_character_says_whose_voices_are_taken(voices, characters, world):
    choice = DefaultVoiceChoice(characters.get("Alex"), voices, world.use.characters_with)
    picked = []
    choice.picked.connect(picked.append)
    assert choice.words == NONE_CHOSEN
    _menu, lines = menu_of(choice, voices)
    assert lines["Deep storyteller"].entry.note == "Default of Robin"
    assert lines["No default voice"].entry.is_chosen
    lines["No default voice"].pressed.emit()
    assert picked == [None]
    choice.show_character(characters.get("Robin"))
    _menu, lines = menu_of(choice, voices)
    assert lines["Deep storyteller"].entry.note == "Picked by itself in new videos"


def test_each_voice_shows_its_length_and_whose_it_is(world):
    line = world.page.lines["deep.wav"]
    assert line._about.words == "deep.wav · 0:06"
    assert line._whose.words == "Default of Robin"
    assert world.page.lines["me.wav"]._whose.words == "No default"


def test_one_voice_plays_at_a_time(world):
    first, second = world.page.lines["deep.wav"], world.page.lines["me.wav"]
    first._play.click()
    world.page._player.moved.emit(0.5)
    assert (first.picture.played, second.picture.played) == (0.5, 0)
    second._play.click()
    assert first.picture.played == 0
    assert (first._play.toolTip(), second._play.toolTip()) == ("Play", "Pause")


def test_dropped_files_are_added_and_faults_are_told(world):
    files = [sound_file(world.folder / "news.wav"), sound_file(world.folder / "long.wav", 40)]
    files += [sound_file(world.folder / "wizard.wav")]
    world.page.add_files(files)
    assert names(world.voices) == ["Deep storyteller", "My voice", "news", "wizard"]
    assert "long.wav is 40 seconds long" in world.page._error.words
    assert world.page._snackbar.words == "2 voices were added"


def test_a_voice_is_found_and_renamed(world, monkeypatch):
    page = world.page
    page._search.set_text("deep")
    assert page.lines["me.wav"].isHidden() and not page.lines["deep.wav"].isHidden()
    page._search.set_text("")
    line = page.lines["me.wav"]
    monkeypatch.setattr(dialogs, "ask_text", lambda *_: "A calm voice")
    line.rename_wanted.emit()
    assert page.lines["me.wav"] is line and line._name.words == "A calm voice"
    assert page._list.indexOf(line) == 0  # the list goes by name


def test_removing_a_voice_says_first_where_it_is_used(world, monkeypatch):
    page, asked = world.page, []
    world.videos.create("trip", "Robin")

    def ask(*words, **_options):
        asked.append(words[2])
        return len(asked) > 1

    monkeypatch.setattr(dialogs, "ask", ask)
    page.lines["deep.wav"].remove_wanted.emit()
    assert "default voice of Robin" in asked[0] and "Videos that use it: trip" in asked[0]
    assert "deep.wav" in page.lines
    page._play(world.voices.get("deep.wav"))
    page.lines["deep.wav"].remove_wanted.emit()
    assert "deep.wav" not in page.lines and page._player.file is None
    page._snackbar._act()
    assert page.lines["deep.wav"]._whose.words == "Default of Robin"
