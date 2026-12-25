import sys

from characteranimator.core import tools
from characteranimator.core.tools import FoundTool
from characteranimator.doctor.status import Status
from characteranimator.doctor.tool_checks import (
    _has_rhubarb_data,
    check_ffmpeg,
    check_resolve,
    check_rhubarb,
)


def test_missing_required_tool_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setattr(tools, "USUAL_FOLDERS", ())
    result = check_ffmpeg(None, tmp_path)
    assert result.status is Status.MISSING
    assert result.required
    assert "prores_ks" in result.fix


def test_wrong_config_path_is_reported(tmp_path):
    result = check_ffmpeg(str(tmp_path / "nowhere" / "ffmpeg"), tmp_path)
    assert result.status is Status.MISSING
    assert "no file is there" in result.detail


def test_tool_that_will_not_run_is_not_fully_ready(tmp_path):
    result = check_ffmpeg(sys.executable, tmp_path)
    assert result.status is Status.NOT_FULLY_READY
    assert "failed" in result.detail


def test_rhubarb_without_its_data_folder_is_not_fully_ready(tmp_path):
    result = check_rhubarb(sys.executable, tmp_path)
    assert result.status is Status.NOT_FULLY_READY
    assert "res folder" in result.detail


def test_rhubarb_data_folder_is_detected(tmp_path):
    program = FoundTool(tmp_path / "rhubarb.exe", "PATH")
    assert _has_rhubarb_data(program) is not None
    (tmp_path / "res").mkdir()
    assert _has_rhubarb_data(program) is None


def test_resolve_may_be_an_app_folder_on_macos(tmp_path):
    app = tmp_path / "DaVinci Resolve.app"
    assert check_resolve(str(app)).status is Status.MISSING
    app.mkdir()
    assert check_resolve(str(app)).status is Status.READY


def test_a_plain_folder_is_not_resolve(tmp_path):
    assert check_resolve(str(tmp_path)).status is Status.MISSING
