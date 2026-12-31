"""The dialogs for characters and recordings start where new files usually are."""

from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QFileDialog

from characteranimator.window import file_picking


def use_folders(monkeypatch, downloads: Path, desktop: Path) -> None:
    folders = dict(zip(file_picking.START_FOLDERS, (str(downloads), str(desktop)), strict=True))
    monkeypatch.setattr(QStandardPaths, "writableLocation", folders.get)


def test_it_starts_in_downloads_else_on_the_desktop(monkeypatch, tmp_path):
    downloads, desktop = tmp_path / "Downloads", tmp_path / "Desktop"
    use_folders(monkeypatch, downloads, desktop)
    assert file_picking.start_folder() == ""
    desktop.mkdir()
    assert file_picking.start_folder() == str(desktop)
    downloads.mkdir()
    assert file_picking.start_folder() == str(downloads)


def test_the_dialog_gets_the_folder_and_gives_the_file(monkeypatch, tmp_path):
    use_folders(monkeypatch, tmp_path, tmp_path)
    asked = []
    answers = iter([str(tmp_path / "voice.wav"), ""])

    def answer(*question):
        asked.append(question)
        return next(answers), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", answer)
    kinds = "Sound (*.wav)"
    assert file_picking.choose_file(None, "Choose", kinds) == tmp_path / "voice.wav"
    assert file_picking.choose_file(None, "Choose", kinds) is None
    assert asked[0] == (None, "Choose", str(tmp_path), kinds)
