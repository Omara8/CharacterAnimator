from pathlib import Path

import pytest

from characteranimator.app.health import (
    HEALTH_ITEMS,
    HealthItem,
    HealthService,
    Place,
    PlaceKind,
    health_items,
    report_text,
)
from characteranimator.app.health_words import DOWNLOAD, health_words
from characteranimator.app.settings_store import SettingsStore
from characteranimator.doctor.status import CheckResult, Status, Step


@pytest.fixture
def settings(tmp_path):
    return SettingsStore(tmp_path / "config.yaml")


def item(*results, required=True, place=None):
    return HealthItem(
        "x", "Thing", "Does it.", required, lambda *_: list(results), "Get it", "Mend it", place
    )


def result(status, found="", detail="", steps=()):
    return CheckResult("part", status, True, found, detail, steps=steps)


def test_an_item_is_as_ready_as_its_worst_part(settings, tmp_path):
    parts = result(Status.READY, "bin/ffmpeg.exe"), result(Status.MISSING)
    report = HealthService(settings, tmp_path).check(item(*parts))
    assert (report.status, report.fix) == (Status.MISSING, "Get it")
    assert report.blocks_videos


def test_something_optional_never_blocks_a_video(settings, tmp_path):
    missing = item(result(Status.MISSING), required=False)
    assert not HealthService(settings, tmp_path).check(missing).blocks_videos


def test_a_check_with_parts_names_only_the_parts_that_failed(settings, tmp_path):
    steps = Step("Installed", Status.READY), Step("Running", Status.NOT_FULLY_READY, "no answer")
    report = HealthService(settings, tmp_path).check(
        item(result(Status.NOT_FULLY_READY, detail="long story", steps=steps))
    )
    assert report.problem == "Running: no answer"


def test_wrong_settings_are_reported_and_not_raised(settings, tmp_path):
    settings.path.write_text("output: {fps: many}", encoding="utf-8")
    report = HealthService(settings, tmp_path).check(item(result(Status.READY)))
    assert report.status is Status.NOT_FULLY_READY
    assert "The frame rate" in report.problem


def test_choosing_a_program_also_finds_the_one_beside_it(settings, tmp_path):
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        (tmp_path / name).touch()
    place = Place(PlaceKind.PROGRAM, "tools.ffmpeg", {"tools.ffprobe": "ffprobe.exe"})
    HealthService(settings, tmp_path).use_place(item(place=place), tmp_path / "ffmpeg.exe")
    assert settings.value("tools.ffprobe") == str(tmp_path / "ffprobe.exe")


def test_every_place_is_a_setting_the_app_accepts(settings, tmp_path):
    service = HealthService(settings, tmp_path)
    for each in (each for each in HEALTH_ITEMS if each.place):
        service.use_place(each, tmp_path / "chosen")
        assert settings.value(each.place.setting) == str(Path(tmp_path / "chosen"))


def test_the_report_text_holds_what_is_wrong_and_the_fix(settings, tmp_path):
    report = HealthService(settings, tmp_path).check(item(result(Status.MISSING)))
    assert "Thing: missing" in report_text([report])
    assert "Get it" in report_text([report])


@pytest.mark.parametrize("system", ["darwin", "linux"])
def test_other_systems_read_nothing_about_windows(system):
    items = health_items(health_words(system, is_packaged=False))
    words = " ".join(
        part for each in items for part in (each.when_missing, each.when_not_ready, str(each.place))
    )
    assert ".exe" not in words and "Windows" not in words


def test_on_windows_the_programs_are_named_as_windows_shows_them():
    items = {each.key: each for each in health_items(health_words("win32", is_packaged=False))}
    assert "ffmpeg.exe" in items["ffmpeg"].when_missing
    assert items["ffmpeg"].place.companions == {"tools.ffprobe": "ffprobe.exe"}


def test_the_packaged_app_points_to_its_own_downloads():
    items = {each.key: each for each in health_items(health_words("win32", is_packaged=True))}
    for key in ("ffmpeg", "rhubarb", "speech", "voice_engine"):
        assert items[key].when_missing == DOWNLOAD
