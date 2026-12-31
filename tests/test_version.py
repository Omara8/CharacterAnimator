"""The version of the app."""

from importlib import metadata

from characteranimator import version


def test_the_source_folder_knows_its_own_version(tmp_path, monkeypatch):
    monkeypatch.setattr(version, "SOURCE_ROOT", tmp_path)
    monkeypatch.setattr(metadata, "version", lambda _name: "0.1.0")
    assert version.app_version() == "0.1.0"
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "9.8.7"\n', encoding="utf-8")
    assert version.app_version() == "9.8.7"
