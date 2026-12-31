import pytest

from characteranimator.config import PROJECT_ROOT
from characteranimator.core.checkpoint import CheckpointStatus, CheckpointStore
from characteranimator.core.manifest import Manifest, load_manifest
from characteranimator.core.registry import Registry, UnknownToolError
from characteranimator.core.runner import (
    AWAITING_APPROVAL,
    FAILED,
    NOT_APPLICABLE,
    RAN,
    UP_TO_DATE,
    Runner,
)
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult

CHAIN = ["a", "b", "c", "d", "e"]


def make_stage(name, reads, writes, runs, *, constant=False, fail=None, skip_write=False):
    class Echo(Stage):
        def run(self, context):
            runs.append(name)
            if fail:
                raise StageError(fail, "do the thing")
            if skip_write:
                return StageResult()
            parts = [
                (context.video_dir / r).read_text(encoding="utf-8")
                for r in reads
                if not r.startswith("puppet/")
            ]
            text = name if constant else f"{name}({'+'.join(parts)})"
            for output in writes:
                (context.video_dir / output).write_text(text, encoding="utf-8")
            return StageResult(metrics={"stage": name})

    return Echo


def chain_manifest(**overrides):
    stages = []
    previous = "script.txt"
    for name in CHAIN:
        stage = {
            "name": name,
            "tool": f"tool_{name}",
            "inputs": [previous],
            "outputs": [f"{name}.txt"],
        }
        stage.update(overrides.get(name, {}))
        stages.append(stage)
        previous = f"{name}.txt"
    return Manifest.model_validate({"sources": ["script.txt"], "stages": stages})


class Setup:
    def __init__(self, tmp_path, manifest, **stage_options):
        self.video_dir = tmp_path / "video"
        self.video_dir.mkdir()
        (self.video_dir / "script.txt").write_text("hello", encoding="utf-8")
        self.runs = []
        self.registry = Registry()
        previous = "script.txt"
        for stage in manifest.stages:
            reads = stage.inputs or [previous]
            self.registry.register(
                stage.tool,
                make_stage(
                    stage.name, reads, stage.outputs, self.runs, **stage_options.get(stage.name, {})
                ),
            )
        self.config = {}
        self.manifest = manifest
        self.puppet_dir = None

    def runner(self, **kwargs):
        context = StageContext(
            video_dir=self.video_dir,
            project_root=PROJECT_ROOT,
            config=self.config,
            tool_paths={},
            puppet_dir=self.puppet_dir,
            log=lambda _message: None,
        )
        return Runner(self.manifest, self.registry, context, **kwargs)

    def run(self, **kwargs):
        run_args = {k: kwargs.pop(k) for k in ("from_stage", "only") if k in kwargs}
        self.runs.clear()
        report = self.runner(**kwargs).run(**run_args)
        return report, list(self.runs)

    def write(self, name, text):
        (self.video_dir / name).write_text(text, encoding="utf-8")


@pytest.fixture
def chain(tmp_path):
    return Setup(tmp_path, chain_manifest())


def actions(report):
    return [(o.stage, o.action) for o in report.outcomes]


def test_first_run_runs_every_stage_and_second_run_skips_all(chain):
    report, ran = chain.run()
    assert ran == CHAIN
    assert [o.action for o in report.outcomes] == [RAN] * 5
    report, ran = chain.run()
    assert ran == []
    assert [o.action for o in report.outcomes] == [UP_TO_DATE] * 5


def test_outputs_and_checkpoints_are_written(chain):
    chain.run()
    store = CheckpointStore(chain.video_dir)
    checkpoint = store.read("c")
    assert checkpoint.status is CheckpointStatus.COMPLETED
    assert checkpoint.outputs == ["c.txt"]
    assert checkpoint.metrics == {"stage": "c"}
    assert list(checkpoint.inputs) == ["b.txt"]
    assert (chain.video_dir / "e.txt").read_text(encoding="utf-8") == "e(d(c(b(a(hello)))))"


def test_editing_a_source_reruns_everything_that_depends_on_it(chain):
    chain.run()
    chain.write("script.txt", "changed")
    _, ran = chain.run()
    assert ran == CHAIN
    assert (chain.video_dir / "e.txt").read_text(encoding="utf-8") == "e(d(c(b(a(changed)))))"


def test_a_rerun_that_changes_nothing_does_not_rerun_later_stages(tmp_path):
    setup = Setup(tmp_path, chain_manifest(), b={"constant": True})
    setup.run()
    setup.write("script.txt", "changed")
    report, ran = setup.run()
    assert ran == ["a", "b"]
    assert [o.action for o in report.outcomes] == [RAN, RAN, UP_TO_DATE, UP_TO_DATE, UP_TO_DATE]


def test_from_forgets_that_stage_and_all_later_ones(chain):
    chain.run()
    _, ran = chain.run(from_stage="c")
    assert ran == ["c", "d", "e"]


def test_only_runs_one_stage_again(chain):
    chain.run()
    report, ran = chain.run(only="c")
    assert ran == ["c"]
    assert actions(report) == [("c", RAN)]


def test_only_refuses_when_an_earlier_stage_is_out_of_date(chain):
    chain.run()
    chain.write("script.txt", "changed")
    report, ran = chain.run(only="c")
    assert ran == []
    assert report.failed
    assert "stage 'a'" in report.outcomes[0].message


def test_only_refuses_when_an_earlier_stage_never_ran(chain):
    report, ran = chain.run(only="b")
    assert ran == []
    assert "stage 'a'" in report.outcomes[0].message


def test_from_and_only_together_are_rejected(chain):
    with pytest.raises(ValueError, match="either"):
        chain.run(from_stage="a", only="b")


def test_unknown_stage_name_lists_the_real_ones(chain):
    with pytest.raises(KeyError, match="a, b, c, d, e"):
        chain.run(only="nope")


def test_missing_input_artifact_stops_before_the_stage_runs(chain):
    (chain.video_dir / "script.txt").unlink()
    report, ran = chain.run()
    assert ran == []
    assert actions(report) == [("a", FAILED)]
    assert report.outcomes[0].message == "missing input 'script.txt'"


def test_missing_output_artifact_is_a_failure(tmp_path):
    setup = Setup(tmp_path, chain_manifest(), c={"skip_write": True})
    report, ran = setup.run()
    assert ran == ["a", "b", "c"]
    assert actions(report)[-1] == ("c", FAILED)
    assert report.outcomes[-1].message == "finished without writing: c.txt"
    assert CheckpointStore(setup.video_dir).read("c").status is CheckpointStatus.FAILED


def test_stage_error_is_recorded_and_the_stage_runs_again_next_time(tmp_path):
    setup = Setup(tmp_path, chain_manifest(), b={"fail": "no good"})
    report, ran = setup.run()
    assert ran == ["a", "b"]
    assert report.outcomes[-1].message == "no good"
    assert report.outcomes[-1].fix == "do the thing"
    assert CheckpointStore(setup.video_dir).read("b").error == "no good"
    setup.registry = Registry()
    for stage in setup.manifest.stages:
        setup.registry.register(
            stage.tool, make_stage(stage.name, stage.inputs, stage.outputs, setup.runs)
        )
    _, ran = setup.run()
    assert ran == ["b", "c", "d", "e"]


def test_deleting_an_output_makes_its_stage_run_again(chain):
    chain.run()
    (chain.video_dir / "c.txt").unlink()
    _, ran = chain.run()
    assert ran == ["c"]


def test_changing_a_listed_setting_reruns_the_stage(tmp_path):
    setup = Setup(tmp_path, chain_manifest(d={"settings": ["output.fps"]}))
    setup.config = {"output": {"fps": 60, "size": [1920, 1080]}}
    setup.run()
    _, ran = setup.run()
    assert ran == []
    setup.config = {"output": {"fps": 30, "size": [1920, 1080]}}
    _, ran = setup.run()
    assert ran == ["d"]


def test_a_setting_that_is_not_listed_changes_nothing(tmp_path):
    setup = Setup(tmp_path, chain_manifest(d={"settings": ["output.fps"]}))
    setup.config = {"output": {"fps": 60, "size": [1920, 1080]}}
    setup.run()
    setup.config = {"output": {"fps": 60, "size": [3840, 2160]}}
    _, ran = setup.run()
    assert ran == []


def test_approval_gate_pauses_until_approved(tmp_path):
    setup = Setup(tmp_path, chain_manifest(c={"human_approval_default": True}))
    report, ran = setup.run()
    assert ran == ["a", "b", "c"]
    assert actions(report)[-1] == ("c", AWAITING_APPROVAL)
    assert report.stopped
    report, ran = setup.run()
    assert ran == []
    assert actions(report)[-1] == ("c", AWAITING_APPROVAL)
    setup.runner().approve("c")
    report, ran = setup.run()
    assert ran == ["d", "e"]
    assert not report.stopped


def test_approval_pause_can_be_turned_off(tmp_path):
    setup = Setup(tmp_path, chain_manifest(c={"human_approval_default": True}))
    report, ran = setup.run(pause_for_approval=False)
    assert ran == CHAIN
    assert not report.stopped


def test_only_refuses_while_an_earlier_stage_waits_for_approval(tmp_path):
    setup = Setup(tmp_path, chain_manifest(b={"human_approval_default": True}))
    setup.run()
    report, ran = setup.run(only="d")
    assert ran == []
    assert "waiting for approval" in report.outcomes[0].message


def test_approving_a_stage_that_is_not_waiting_is_an_error(chain):
    chain.run()
    with pytest.raises(ValueError, match="not waiting"):
        chain.runner().approve("c")


def test_a_stage_that_does_not_apply_is_skipped_and_later_stages_go_on(tmp_path):
    manifest = chain_manifest()
    setup = Setup(tmp_path, manifest)

    class Skipped(Stage):
        def applies(self, _context):
            return False

        def run(self, _context):
            raise AssertionError("must not run")

    setup.registry = Registry()
    for stage in manifest.stages:
        cls = (
            Skipped
            if stage.name == "b"
            else make_stage(stage.name, stage.inputs, stage.outputs, setup.runs)
        )
        setup.registry.register(stage.tool, cls)
    setup.write("b.txt", "provided")
    report, ran = setup.run()
    assert ("b", NOT_APPLICABLE) in actions(report)
    assert ran == ["a", "c", "d", "e"]


def test_missing_requirement_is_named(tmp_path):
    manifest = chain_manifest()
    setup = Setup(tmp_path, manifest)

    class NeedsThings(Stage):
        requirements = ("cmd:definitely-not-installed-xyz", "python:definitely_not_a_module_xyz")

        def run(self, _context):
            raise AssertionError("must not run")

    setup.registry = Registry()
    for stage in manifest.stages:
        setup.registry.register(stage.tool, NeedsThings)
    report = setup.runner().run()
    assert actions(report) == [("a", FAILED)]
    message = report.outcomes[0].message
    assert "definitely-not-installed-xyz" in message
    assert "definitely_not_a_module_xyz" in message


def test_puppet_folder_is_hashed_as_an_input(tmp_path):
    manifest = Manifest.model_validate(
        {
            "sources": ["script.txt", "puppet/"],
            "stages": [
                {
                    "name": "a",
                    "tool": "tool_a",
                    "inputs": ["script.txt", "puppet/"],
                    "outputs": ["a.txt"],
                }
            ],
        }
    )
    setup = Setup(tmp_path, manifest)
    setup.puppet_dir = tmp_path / "puppet"
    (setup.puppet_dir / "parts").mkdir(parents=True)
    (setup.puppet_dir / "parts" / "head.png").write_bytes(b"one")
    setup.run()
    _, ran = setup.run()
    assert ran == []
    (setup.puppet_dir / "parts" / "head.png").write_bytes(b"two")
    _, ran = setup.run()
    assert ran == ["a"]


def test_puppet_input_without_a_chosen_puppet_is_a_clear_failure(tmp_path):
    manifest = Manifest.model_validate(
        {
            "sources": ["script.txt", "puppet/rig.json"],
            "stages": [
                {"name": "a", "tool": "tool_a", "inputs": ["puppet/rig.json"], "outputs": ["a.txt"]}
            ],
        }
    )
    setup = Setup(tmp_path, manifest)
    report, ran = setup.run()
    assert ran == []
    assert "none was chosen" in report.outcomes[0].message


def test_optional_input_counts_when_present_and_when_absent(tmp_path):
    manifest = Manifest.model_validate(
        {
            "sources": ["script.txt", "recording.wav"],
            "stages": [
                {
                    "name": "a",
                    "tool": "tool_a",
                    "inputs": ["script.txt"],
                    "optional_inputs": ["recording.wav"],
                    "outputs": ["a.txt"],
                }
            ],
        }
    )
    setup = Setup(tmp_path, manifest)
    setup.run()
    _, ran = setup.run()
    assert ran == []
    setup.write("recording.wav", "audio")
    _, ran = setup.run()
    assert ran == ["a"]


def test_checkpoint_writes_leave_no_temporary_files_and_archive_old_ones(chain):
    chain.run()
    chain.run(from_stage="c")
    folder = chain.video_dir / "checkpoints"
    assert not list(folder.glob(".tmp-*"))
    archived = sorted(p.name.split("-")[0] for p in (folder / "history").glob("*.json"))
    assert archived == ["c", "d", "e"]


def test_unreadable_checkpoint_write_cleans_up_its_temporary_file(chain):
    chain.run()
    store = CheckpointStore(chain.video_dir)
    checkpoint = store.read("a")
    checkpoint.metrics = {"bad": object()}
    with pytest.raises(TypeError):
        store.write(checkpoint)
    assert not list((chain.video_dir / "checkpoints").glob(".tmp-*"))


# --- manifest ----------------------------------------------------------------------------


def manifest_with(stages, sources=("script.txt",)):
    return {"sources": list(sources), "stages": stages}


def test_the_puppet_manifest_has_six_stages():
    manifest = load_manifest(PROJECT_ROOT / "pipeline_defs" / "puppet_2d.yaml")
    assert [s.name for s in manifest.stages] == [
        "voice",
        "timing",
        "director",
        "render_encode",
        "sound",
        "export",
    ]
    assert manifest.stages[manifest.index_of("director")].human_approval_default


def test_duplicate_stage_names_are_rejected():
    stage = {"name": "a", "tool": "t", "inputs": ["script.txt"], "outputs": ["x"]}
    other = {"name": "a", "tool": "t", "inputs": ["script.txt"], "outputs": ["y"]}
    with pytest.raises(ValueError, match="appears twice"):
        Manifest.model_validate(manifest_with([stage, other]))


def test_reading_an_artifact_nobody_provides_is_rejected():
    stage = {"name": "a", "tool": "t", "inputs": ["ghost.txt"], "outputs": ["x"]}
    with pytest.raises(ValueError, match="neither a source"):
        Manifest.model_validate(manifest_with([stage]))


def test_reading_an_artifact_a_later_stage_writes_is_rejected():
    first = {"name": "a", "tool": "t", "inputs": ["later.txt"], "outputs": ["x"]}
    second = {"name": "b", "tool": "t", "inputs": ["x"], "outputs": ["later.txt"]}
    with pytest.raises(ValueError, match="earlier stage"):
        Manifest.model_validate(manifest_with([first, second]))


def test_two_stages_writing_the_same_artifact_is_rejected():
    first = {"name": "a", "tool": "t", "inputs": ["script.txt"], "outputs": ["x"]}
    second = {"name": "b", "tool": "t", "inputs": ["script.txt"], "outputs": ["x"]}
    with pytest.raises(ValueError, match="already provides"):
        Manifest.model_validate(manifest_with([first, second]))


def test_writing_over_a_source_is_rejected():
    stage = {"name": "a", "tool": "t", "inputs": ["script.txt"], "outputs": ["script.txt"]}
    with pytest.raises(ValueError, match="sources list"):
        Manifest.model_validate(manifest_with([stage]))


def test_writing_into_a_puppet_is_rejected():
    stage = {"name": "a", "tool": "t", "inputs": ["script.txt"], "outputs": ["puppet/x.json"]}
    with pytest.raises(ValueError, match="never into a puppet"):
        Manifest.model_validate(manifest_with([stage]))


def test_unknown_manifest_keys_are_rejected():
    stage = {"name": "a", "tool": "t", "outputs": ["x"], "colour": "red"}
    with pytest.raises(ValueError, match="colour"):
        Manifest.model_validate(manifest_with([stage]))


# --- registry ----------------------------------------------------------------------------


def test_registering_a_tool_twice_is_rejected():
    registry = Registry()
    registry.register("t", make_stage("a", [], [], []))
    with pytest.raises(ValueError, match="already registered"):
        registry.register("t", make_stage("a", [], [], []))


def test_unknown_tool_is_reported():
    with pytest.raises(UnknownToolError, match="no stage is registered"):
        Registry().get("nope")


def test_unknown_requirement_kind_is_rejected(tmp_path):
    class Odd(Stage):
        requirements = ("magic:wand",)

        def run(self, _context):
            return StageResult()

    registry = Registry()
    registry.register("odd", Odd)
    with pytest.raises(ValueError, match="unknown requirement"):
        registry.missing_requirements("odd", {}, tmp_path)


def test_python_requirement_that_is_installed_is_met(tmp_path):
    class Wants(Stage):
        requirements = ("python:json",)

        def run(self, _context):
            return StageResult()

    registry = Registry()
    registry.register("wants", Wants)
    assert registry.missing_requirements("wants", {}, tmp_path) == []
