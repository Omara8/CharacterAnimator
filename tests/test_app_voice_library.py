import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.voice_library import VoiceLibrary


@pytest.fixture
def sound(tmp_path):
    file = tmp_path / "take 1.wav"
    file.write_bytes(b"sound")
    return file


@pytest.fixture
def library(tmp_path):
    return VoiceLibrary(tmp_path)


def test_a_renamed_voice_keeps_its_id(library, sound):
    voice = library.add(sound)
    library.rename(voice.id, "Storyteller")
    assert [(one.id, one.name) for one in library.all()] == [("take 1.wav", "Storyteller")]


def test_the_voice_of_a_setting_is_found(library, sound):
    voice = library.add(sound, "Storyteller")
    assert library.of_file(str(voice.file)) == voice
    assert library.of_file("voices/take 1.wav") == voice
    assert library.of_file(str(sound)) is None


def test_a_removed_voice_is_gone_but_kept(library, sound):
    voice = library.add(sound)
    assert library.remove(voice.id).is_file()
    assert library.all() == []


def test_only_sound_files_become_voices(library, tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    with pytest.raises(AppError, match="cannot be used as a voice"):
        library.add(tmp_path / "notes.txt")


def test_two_voices_never_have_the_same_name(library, sound):
    first = library.add(sound, "Storyteller")
    second = library.add(sound, "storyteller")
    assert [first.name, second.name] == ["Storyteller", "storyteller 2"]
    with pytest.raises(AppError, match="already a voice called"):
        library.rename(second.id, "Storyteller")
    library.rename(first.id, "STORYTELLER")
    assert library.get(first.id).name == "STORYTELLER"
