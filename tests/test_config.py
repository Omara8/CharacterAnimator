import pytest

from characteranimator.config import load_config, tool_paths


def test_missing_file_means_no_settings(tmp_path):
    assert load_config(tmp_path / "config.yaml") == {}


def test_empty_file_means_no_settings(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("", encoding="utf-8")
    assert load_config(path) == {}


def test_settings_are_read(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("tools:\n  ffmpeg: tools/ffmpeg.exe\n", encoding="utf-8")
    assert tool_paths(load_config(path)) == {"ffmpeg": "tools/ffmpeg.exe"}


def test_top_level_list_is_rejected(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("- one\n- two\n", encoding="utf-8")
    with pytest.raises(ValueError, match="key: value"):
        load_config(path)


def test_tools_section_must_be_pairs():
    with pytest.raises(ValueError, match="tools"):
        tool_paths({"tools": ["ffmpeg"]})


def test_blank_tool_paths_are_ignored():
    assert tool_paths({"tools": {"ffmpeg": None, "rhubarb": ""}}) == {}


def test_no_tools_section_means_no_paths():
    assert tool_paths({}) == {}
