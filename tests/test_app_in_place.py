"""What the app sets up in the place where it is needed: tags, models in use, coming on together."""

import sys
import threading
import uuid

import pytest

from characteranimator.app.files import write_text_safely
from characteranimator.app.models_in_use import ModelsInUse
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_keeping import keep_sample
from characteranimator.performance.tags import unknown_tags
from characteranimator.script import parse_script, spoken_words
from fake_ai_folder import install_engine, install_model


def test_a_tag_split_over_two_lines_still_works():
    text = "Good, [palm up,\n  stop] stop.\nThen [nonsense] go."
    words = parse_script(text)
    assert [(word.text, word.tag) for word in words][:2] == [
        ("Good,", "base"),
        ("stop.", "palm up, stop"),
    ]
    assert [(tag.name, tag.line) for tag in unknown_tags(text)] == [("nonsense", 3)]
    assert spoken_words(text) == ["Good,", "stop.", "Then", "go."]


def test_a_bracket_that_is_never_closed_swallows_nothing():
    text = "One [two\n\nthree] four"
    assert "three]" in [word.text for word in parse_script(text)]


def test_the_model_in_use_is_known_and_can_be_changed(tmp_path):
    settings = SettingsStore(tmp_path / "config.yaml")
    settings.change("ai_folder", str(tmp_path / "ai"))
    folder = install_engine(tmp_path / "ai")
    in_use = ModelsInUse(settings, tmp_path)
    assert in_use.now() == set()
    install_model(folder, "qwen3-tts-1.7b")
    install_model(folder, "omnivoice")
    assert in_use.now() == {"qwen3-tts-1.7b"}
    in_use.use("omnivoice")
    assert in_use.now() == {"omnivoice"}


def test_copied_voices_never_replace_each_other(tmp_path):
    sound = tmp_path / "me.WAV"
    sound.write_bytes(b"RIFF")
    kept = [keep_sample(sound, "clip", tmp_path / "voices").name for _ in range(2)]
    assert kept == ["clip.wav", "clip 2.wav"]


@pytest.mark.skipif(sys.platform != "win32", reason="What Windows starts by itself")
def test_coming_on_together_is_written_and_removed_again(monkeypatch, tmp_path):
    import winreg

    from characteranimator.service import together, with_windows

    monkeypatch.setattr(with_windows, "program_path", lambda: tmp_path / "CharacterAnimator.exe")
    asked = []
    place = rf"Software\CharacterAnimator-test-{uuid.uuid4().hex}"
    one = together.Together(lambda: asked.append("start"), lambda: asked.append("stop"), place)
    try:
        assert not one.is_on()
        one.turn_on()
        assert one.is_on()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, place) as key:
            command = winreg.QueryValueEx(key, together.NAME)[0]
        assert command == f'"{tmp_path / "CharacterAnimator.exe"}" live follow'
        one.turn_off()
        assert not one.is_on()
        assert asked == ["start", "stop"]
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, place)


@pytest.mark.skipif(sys.platform != "win32", reason="Other systems replace an open file")
def test_a_file_that_is_read_at_that_moment_can_still_be_saved(tmp_path):
    file = tmp_path / "config.yaml"
    file.write_text("old", encoding="utf-8")
    reader = file.open(encoding="utf-8")
    threading.Timer(0.1, reader.close).start()
    write_text_safely(file, "new")
    assert file.read_text(encoding="utf-8") == "new"
