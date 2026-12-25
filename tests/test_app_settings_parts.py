"""The Settings screen's rules that need no window: folders, speech models and licences."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from characteranimator.app import settings_speech
from characteranimator.app.errors import AppError
from characteranimator.app.settings_about import open_source_parts
from characteranimator.app.settings_places import VideosFolder
from characteranimator.app.settings_speech import SpeechChoice
from characteranimator.app.settings_store import SettingsStore

IDLE = SimpleNamespace(current=None, waiting=[])


@pytest.fixture
def settings(tmp_path):
    return SettingsStore(tmp_path / "config.yaml")


def speech_model(folder: Path) -> Path:
    folder.mkdir()
    (folder / "model.bin").write_bytes(b"0")
    (folder / "config.json").write_text(json.dumps({"suppress_ids_begin": []}))
    (folder / "vocabulary.json").write_text("[]")
    (folder / "tokenizer.json").touch()
    return folder


def test_the_videos_folder_changes_only_for_another_folder(settings, tmp_path):
    folder = VideosFolder(settings, IDLE, tmp_path)
    assert folder.move_to(tmp_path / "films")
    assert folder.path == tmp_path / "films"
    assert not folder.move_to(tmp_path / "films")


@pytest.mark.parametrize("jobs", [{"current": 1, "waiting": []}, {"current": None, "waiting": [1]}])
def test_the_videos_folder_stays_while_a_video_is_made(settings, tmp_path, jobs):
    folder = VideosFolder(settings, SimpleNamespace(**jobs), tmp_path)
    with pytest.raises(AppError, match="being made"):
        folder.move_to(tmp_path / "films")
    assert settings.load() == {}


def test_a_speech_model_folder_is_used_and_shown(settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings_speech, "find_models", lambda _folder: [])
    model = speech_model(tmp_path / "small.en")
    speech = SpeechChoice(settings, tmp_path)
    settings.change("speech.device", "processor")
    speech.use_folder(model)
    found = speech.look()
    assert not speech.is_automatic
    assert [each.folder for each in found.models] == [model]
    assert found.in_use.folder == model
    assert found.hardware.startswith("Processor")
    speech.use_best()
    assert speech.is_automatic


def test_a_folder_without_a_speech_model_is_refused(settings, tmp_path):
    with pytest.raises(AppError) as refused:
        SpeechChoice(settings, tmp_path).use_folder(tmp_path)
    assert "faster-whisper" in refused.value.fix
    assert settings.load() == {}


def test_every_part_of_the_app_names_its_licence():
    parts = open_source_parts()
    assert "numpy" in [part.name for part in parts]
    assert all(part.version and part.licence and "\n" not in part.licence for part in parts)
