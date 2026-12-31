import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import soundfile

from characteranimator.config import PROJECT_ROOT
from characteranimator.core.stage import StageContext, StageError
from characteranimator.export import resolve
from characteranimator.export.fcpxml import build_fcpxml
from characteranimator.stages.exporter import Exporter


def make_video_folder(tmp_path, seconds=2.0, rate=48000):
    folder = tmp_path / "My Video"
    folder.mkdir()
    soundfile.write(folder / "voice.wav", np.zeros(int(seconds * rate), "float32"), rate)
    (folder / "avatar.mov").write_bytes(b"not a real video")
    return folder


def context(folder, **export):
    return StageContext(
        video_dir=folder,
        project_root=PROJECT_ROOT,
        config={"export": export, "output": {"width": 1920, "height": 1080, "fps": 60}},
        tool_paths={},
        log=lambda _message: None,
    )


def parse(folder):
    return ET.parse(folder / "timeline.fcpxml").getroot()


# --- the timeline file -------------------------------------------------------------------


def test_timeline_has_the_avatar_above_the_footage_and_the_voice_below(tmp_path):
    folder = make_video_folder(tmp_path)
    Exporter().run(context(folder, mode="file"))
    root = parse(folder)
    spine = root.find(".//spine")
    gap = spine.find("gap")
    clips = {clip.get("name"): clip for clip in gap.findall("asset-clip")}
    assert clips["avatar"].get("lane") == "1"
    assert clips["voice"].get("lane") == "-1"
    assert len(spine) == 1


def test_both_clips_start_together_and_last_as_long_as_the_voice(tmp_path):
    folder = make_video_folder(tmp_path, seconds=2.5)
    Exporter().run(context(folder, mode="file"))
    root = parse(folder)
    expected = f"{round(2.5 * 60)}/60s"
    for clip in root.iter("asset-clip"):
        assert clip.get("offset") == "0s" and clip.get("start") == "0s"
        assert clip.get("duration") == expected
    assert root.find(".//sequence").get("duration") == expected


def test_timeline_uses_the_configured_frame_rate_and_size(tmp_path):
    folder = make_video_folder(tmp_path)
    text = build_fcpxml(
        name="x",
        avatar=folder / "avatar.mov",
        voice=folder / "voice.wav",
        fps=30,
        width=1280,
        height=720,
        frames=60,
        audio_rate=48000,
    )
    fmt = ET.fromstring(text.encode("utf-8")).find(".//format")
    assert fmt.get("frameDuration") == "1/30s"
    assert (fmt.get("width"), fmt.get("height")) == ("1280", "720")


def test_assets_point_at_the_real_files_by_absolute_path(tmp_path):
    folder = make_video_folder(tmp_path)
    Exporter().run(context(folder, mode="file"))
    root = parse(folder)
    sources = [rep.get("src") for rep in root.iter("media-rep")]
    assert all(src.startswith("file:///") for src in sources)
    assert any(src.endswith("My%20Video/avatar.mov") for src in sources)
    assert any(src.endswith("My%20Video/voice.wav") for src in sources)


def test_every_clip_refers_to_an_asset_that_exists(tmp_path):
    folder = make_video_folder(tmp_path)
    Exporter().run(context(folder, mode="file"))
    root = parse(folder)
    assets = {asset.get("id") for asset in root.iter("asset")}
    assert {clip.get("ref") for clip in root.iter("asset-clip")} <= assets


def test_project_name_defaults_to_the_video_folder_and_can_be_set(tmp_path):
    folder = make_video_folder(tmp_path)
    Exporter().run(context(folder, mode="file"))
    assert parse(folder).find(".//project").get("name") == "My Video"
    Exporter().run(context(folder, mode="file", project_name='Boss "review" & more'))
    assert parse(folder).find(".//project").get("name") == 'Boss "review" & more'


# --- the modes ---------------------------------------------------------------------------


def test_video_only_mode_does_not_apply_and_writes_nothing(tmp_path):
    folder = make_video_folder(tmp_path)
    assert not Exporter().applies(context(folder, mode="video"))
    assert Exporter().applies(context(folder, mode="file"))
    on_blue = context(folder, mode="video")
    on_blue.config["performance"] = {"background": "blue"}
    assert Exporter().applies(on_blue)
    assert not (folder / "timeline.fcpxml").exists()


@pytest.mark.parametrize(("name", "colour"), [("green", (0, 255, 0)), ("blue", (0, 0, 255))])
def test_a_plain_background_makes_a_full_video_and_keeps_the_transparent_one(
    tmp_path, name, colour
):
    folder = make_video_folder(tmp_path, seconds=0.5)
    ffmpeg = shutil.which("ffmpeg")
    red_box = "color=c=red:s=32x32:r=60:d=0.5,format=rgba,pad=64:64:32:32:color=black@0"
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", red_box]
        + ["-c:v", "prores_ks", "-pix_fmt", "yuva444p10le", str(folder / "avatar.mov")],
        check=True,
    )
    see_through = (folder / "avatar.mov").read_bytes()
    given = context(folder, mode="video")
    given.config["performance"] = {"background": name}
    given.config["output"] = {"width": 64, "height": 64, "fps": 60}
    Exporter().run(given)
    raw = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(folder / "video.mp4")]
        + ["-map", "0:v", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        check=True,
        capture_output=True,
    ).stdout
    pictures = np.frombuffer(raw, np.uint8).reshape(-1, 64, 64, 3).astype(int)
    assert len(pictures) == 30
    assert np.abs(pictures[:, 8, 8] - colour).max() < 12
    assert np.abs(pictures[:, 48, 48] - (255, 0, 0)).max() < 12
    listed = subprocess.run(
        [ffmpeg, "-i", str(folder / "video.mp4")], capture_output=True, text=True, check=False
    ).stderr
    assert "Audio: aac" in listed
    assert (folder / "avatar.mov").read_bytes() == see_through
    assert not (folder / "timeline.fcpxml").exists()


def test_file_mode_never_touches_resolve(tmp_path, monkeypatch):
    folder = make_video_folder(tmp_path)

    def forbidden():
        raise AssertionError("file mode must not call Resolve")

    monkeypatch.setattr(resolve, "connect", forbidden)
    result = Exporter().run(context(folder, mode="file"))
    assert result.metrics == {"mode": "file", "timeline": "timeline.fcpxml"}
    assert result.warnings == []


@pytest.mark.parametrize("mode", ["resolve-new", "resolve-open"])
def test_unreachable_resolve_falls_back_to_the_file_and_says_why(tmp_path, monkeypatch, mode):
    folder = make_video_folder(tmp_path)
    monkeypatch.setattr(resolve, "connect", lambda: (None, "Resolve is not running"))
    result = Exporter().run(context(folder, mode=mode))
    assert (folder / "timeline.fcpxml").is_file()
    assert result.metrics["fell_back_to_file"] is True
    assert "Resolve is not running" in result.warnings[0]
    assert "timeline file was written instead" in result.warnings[0]


def test_strict_mode_fails_after_writing_the_file(tmp_path, monkeypatch):
    folder = make_video_folder(tmp_path)
    monkeypatch.setattr(resolve, "connect", lambda: (None, "Resolve is not running"))
    with pytest.raises(StageError, match="Resolve is not running"):
        Exporter().run(context(folder, mode="resolve-new", strict=True))
    assert (folder / "timeline.fcpxml").is_file()


class FakeProject:
    def __init__(self, imports):
        self.imports = imports

    def GetMediaPool(self):  # noqa: N802 (Resolve's own names)
        return self

    def ImportTimelineFromFile(self, path, options):  # noqa: N802
        self.imports.append((Path(path).name, options))
        return object()


class FakeManager:
    def __init__(self, imports, current=True):
        self.imports = imports
        self.created = []
        self.current = FakeProject(imports) if current else None

    def CreateProject(self, name):  # noqa: N802
        self.created.append(name)
        return FakeProject(self.imports)

    def GetCurrentProject(self):  # noqa: N802
        return self.current


class FakeResolve:
    def __init__(self, current=True):
        self.imports = []
        self.manager = FakeManager(self.imports, current)

    def GetProjectManager(self):  # noqa: N802
        return self.manager

    def GetProductName(self):  # noqa: N802
        return "DaVinci Resolve Studio"


def test_new_project_mode_creates_a_project_and_imports_the_timeline(tmp_path, monkeypatch):
    folder = make_video_folder(tmp_path)
    fake = FakeResolve()
    monkeypatch.setattr(resolve, "connect", lambda: (fake, ""))
    result = Exporter().run(context(folder, mode="resolve-new"))
    assert fake.manager.created == ["My Video"]
    assert fake.imports == [
        ("timeline.fcpxml", {"timelineName": "My Video", "importSourceClips": True})
    ]
    assert result.metrics["resolve_edition"] == "DaVinci Resolve Studio"
    assert result.warnings == []


class FakeTimeline:
    """A timeline that already has two video tracks and one audio track."""

    def __init__(self):
        self.tracks = {"video": ["V1", "V2"], "audio": ["A1"]}

    def AddTrack(self, kind, _shape=None):  # noqa: N802
        self.tracks[kind].append("")
        return True

    def DeleteTrack(self, kind, index):  # noqa: N802
        self.tracks[kind].pop(index - 1)

    def GetTrackCount(self, kind):  # noqa: N802
        return len(self.tracks[kind])

    def SetTrackName(self, kind, index, name):  # noqa: N802
        self.tracks[kind][index - 1] = name

    def GetStartFrame(self):  # noqa: N802
        return 216000


@pytest.fixture
def open_timeline(monkeypatch):
    """A running Resolve with a timeline open; `placed` collects what is put on it."""
    fake = FakeResolve()
    project = fake.manager.current
    project.timeline, project.placed = FakeTimeline(), []
    project.GetCurrentTimeline = lambda: project.timeline
    project.ImportMedia = lambda files: [Path(files[0]).name]
    project.AppendToTimeline = lambda clips: project.placed.extend(clips) or clips
    monkeypatch.setattr(resolve, "connect", lambda: (fake, ""))
    return project


def test_open_project_mode_uses_new_tracks_of_the_open_timeline(tmp_path, open_timeline):
    result = Exporter().run(context(make_video_folder(tmp_path), mode="resolve-open"))
    assert result.warnings == []
    assert open_timeline.imports == []  # no second timeline
    assert open_timeline.timeline.tracks == {
        "video": ["V1", "V2", "My Video"],
        "audio": ["A1", "My Video"],
    }
    assert open_timeline.placed == [
        {"mediaPoolItem": "avatar.mov", "trackIndex": 3, "recordFrame": 216000, "mediaType": 1},
        {"mediaPoolItem": "voice.wav", "trackIndex": 2, "recordFrame": 216000, "mediaType": 2},
    ]


def test_a_failure_halfway_leaves_no_new_tracks_behind(tmp_path, open_timeline):
    open_timeline.AppendToTimeline = lambda clips: clips[0]["mediaPoolItem"] == "avatar.mov"
    result = Exporter().run(context(make_video_folder(tmp_path), mode="resolve-open"))
    assert "would not place voice.wav" in result.warnings[0]
    assert open_timeline.timeline.tracks == {"video": ["V1", "V2"], "audio": ["A1"]}


def test_open_project_mode_without_an_open_timeline_falls_back(tmp_path, open_timeline):
    open_timeline.timeline = None
    result = Exporter().run(context(make_video_folder(tmp_path), mode="resolve-open"))
    assert "No timeline is open" in result.warnings[0]


def test_open_project_mode_without_an_open_project_falls_back(tmp_path, monkeypatch):
    folder = make_video_folder(tmp_path)
    monkeypatch.setattr(resolve, "connect", lambda: (FakeResolve(current=False), ""))
    result = Exporter().run(context(folder, mode="resolve-open"))
    assert "No project is open" in result.warnings[0]


def test_a_project_name_resolve_refuses_falls_back(tmp_path, monkeypatch):
    folder = make_video_folder(tmp_path)
    fake = FakeResolve()
    fake.manager.CreateProject = lambda _name: None
    monkeypatch.setattr(resolve, "connect", lambda: (fake, ""))
    result = Exporter().run(context(folder, mode="resolve-new"))
    assert "would not create a project" in result.warnings[0]


def test_missing_scripting_module_is_reported(tmp_path):
    app, reason = resolve.connect(tmp_path / "nowhere")
    assert app is None
    assert "scripting module was not found" in reason
