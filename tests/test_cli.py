import pytest
from typer.testing import CliRunner

from characteranimator import cli
from characteranimator.core.registry import Registry
from characteranimator.core.stage import Stage, StageResult
from characteranimator.pipeline import MANIFESTS, build_registry, pipeline_for
from characteranimator.stages.exporter import Exporter
from synthetic import make_synthetic_puppet

runner = CliRunner()

OUTPUTS = {
    "voice_source": ["voice.wav"],
    "timing_analyzer": ["words.json", "mouth_cues.json"],
    "animation_director": ["curves.npz", "director_report.json"],
    "puppet_renderer": ["avatar.mov"],
    "finished_sound": ["sound.wav"],
    "exporter": [],
}


def fake_stage(tool):
    class Fake(Stage):
        def run(self, context):
            for name in OUTPUTS[tool]:
                (context.video_dir / name).write_text(tool, encoding="utf-8")
            return StageResult()

    return Fake


@pytest.fixture
def project(tmp_path, monkeypatch):
    registry = Registry()
    for tool in OUTPUTS:
        registry.register(tool, fake_stage(tool))
    monkeypatch.setattr(cli, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(cli, "build_registry", lambda: registry)
    video = tmp_path / "videos" / "demo"
    video.mkdir(parents=True)
    (video / "script.txt").write_text("hello", encoding="utf-8")
    (video / "recording.wav").write_text("audio", encoding="utf-8")
    make_synthetic_puppet(tmp_path / "puppets" / "synthetic")
    return tmp_path


def make(*args):
    return runner.invoke(cli.app, ["make", "demo", "--puppet", "synthetic", *args])


def test_every_kind_of_character_has_stages_that_exist(tmp_path):
    registry = build_registry()
    assert all(file.is_file() for file in MANIFESTS.values())
    for marker in ("model.glb", "rig.json"):
        folder = tmp_path / marker
        folder.mkdir()
        (folder / marker).touch()
        stages = pipeline_for(folder).stages
        assert stages[0].name == "voice"
        assert all(registry.get(stage.tool) for stage in stages)


@pytest.mark.usefixtures("project")
def test_make_pauses_for_approval_after_the_director():
    result = make()
    assert result.exit_code == 0
    assert "director: awaiting approval" in result.output
    assert "characteranimator approve demo director" in result.output
    assert "render_encode" not in result.output


@pytest.mark.usefixtures("project")
def test_approve_then_make_finishes_the_rest():
    make()
    approved = runner.invoke(cli.app, ["approve", "demo", "director", "--puppet", "synthetic"])
    assert approved.exit_code == 0
    result = make()
    assert "render_encode: ran" in result.output
    assert "voice: up to date" in result.output


@pytest.mark.usefixtures("project")
def test_no_pause_runs_everything_in_one_go():
    result = make("--no-pause")
    assert result.exit_code == 0
    assert "render_encode: ran" in result.output
    assert "export: ran" in result.output


@pytest.mark.usefixtures("project")
def test_video_only_export_skips_the_export_stage(project, monkeypatch):
    registry = Registry()
    for tool in OUTPUTS:
        registry.register(tool, Exporter if tool == "exporter" else fake_stage(tool))
    monkeypatch.setattr(cli, "build_registry", lambda: registry)
    result = make("--no-pause", "--export", "video")
    assert "export: not needed this time" in result.output
    assert not (project / "videos" / "demo" / "timeline.fcpxml").exists()


@pytest.mark.usefixtures("project")
def test_from_runs_a_stage_and_everything_after_it():
    make("--no-pause")
    result = make("--no-pause", "--from", "director")
    assert "voice: up to date" in result.output
    assert "director: ran" in result.output


@pytest.mark.usefixtures("project")
def test_an_unknown_stage_name_is_a_clear_error():
    result = make("--only", "nope")
    assert result.exit_code == 2
    assert "no stage named 'nope'" in result.output


def test_nothing_to_say_is_reported(project):
    (project / "videos" / "demo" / "script.txt").unlink()
    (project / "videos" / "demo" / "recording.wav").unlink()
    result = make()
    assert result.exit_code == 2
    assert "no script and no recording" in result.output


@pytest.mark.usefixtures("project")
def test_a_character_that_is_not_there_is_reported():
    result = runner.invoke(cli.app, ["make", "demo", "--puppet", "ghost"])
    assert result.exit_code == 2
    assert "no longer there" in result.output


@pytest.mark.usefixtures("project")
def test_a_failing_stage_gives_a_non_zero_exit_and_its_fix(monkeypatch):
    from characteranimator.core.stage import StageError

    class Failing(Stage):
        def run(self, _context):
            raise StageError("no good", "do the thing")

    registry = Registry()
    for tool in OUTPUTS:
        registry.register(tool, Failing if tool == "timing_analyzer" else fake_stage(tool))
    monkeypatch.setattr(cli, "build_registry", lambda: registry)
    result = make("--no-pause")
    assert result.exit_code == 1
    assert "timing: failed - no good" in result.output
    assert "Fix: do the thing" in result.output


@pytest.mark.usefixtures("project")
def test_approving_a_stage_that_is_not_waiting_is_reported():
    make("--no-pause")
    result = runner.invoke(cli.app, ["approve", "demo", "director", "--puppet", "synthetic"])
    assert result.exit_code == 2
    assert "not waiting for approval" in result.output


def test_videos_folder_setting_moves_the_videos(project):
    (project / "elsewhere").mkdir()
    (project / "videos").rename(project / "elsewhere" / "videos")
    assert make().exit_code == 2
    (project / "config.yaml").write_text("videos_folder: elsewhere/videos", encoding="utf-8")
    assert make().exit_code != 2
