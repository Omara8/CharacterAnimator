"""Command line entry point: `characteranimator <command>`."""

from dataclasses import replace
from pathlib import Path
from typing import Annotated

import typer

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.data_folder import CHARACTERS_FOLDER, ready_characters_folder
from characteranimator.app.engine import refuse_unready
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_context import VideoContexts
from characteranimator.app.video_file import VideoDetails, read_details
from characteranimator.character_kind import CharacterKind
from characteranimator.config import (
    CONFIG_FILE,
    PROJECT_ROOT,
    load_config,
    output_settings,
    videos_dir,
)
from characteranimator.core.finding import Finding
from characteranimator.core.runner import AWAITING_APPROVAL, Runner, StageOutcome
from characteranimator.core.stage import StageError
from characteranimator.doctor.report import format_report
from characteranimator.doctor.runner import run_all
from characteranimator.doctor.status import exit_code
from characteranimator.performance.character_check import check_character
from characteranimator.pipeline import build_registry, pipeline_for
from characteranimator.preview import render_preview
from characteranimator.puppet.check import check_puppet
from characteranimator.puppet.keyer import key_folder

app = typer.Typer(no_args_is_help=True, add_completion=False)
puppet_app = typer.Typer(no_args_is_help=True, help="Check a puppet, or prepare its pictures.")
app.add_typer(puppet_app, name="puppet")
character_app = typer.Typer(no_args_is_help=True, help="Check or add a 3D character.")
app.add_typer(character_app, name="character")

VideoArgument = Annotated[str, typer.Argument(help="The folder name in your videos folder")]
CharacterOption = Annotated[
    str | None, typer.Option("--character", "--puppet", help="Folder name under puppets/")
]


@app.callback()
def main() -> None:
    """CharacterAnimator: a character and a script or recording in, an animated video out."""
    try:
        ready_characters_folder(PROJECT_ROOT)
    except AppError as error:
        typer.echo(str(error))
        typer.echo(f"    Fix: {error.fix}")
        raise typer.Exit(1) from error


@app.command()
def doctor() -> None:
    """Check the needed tools and libraries; exits non-zero if a required one is missing."""
    results = run_all(load_config(), PROJECT_ROOT)
    typer.echo(format_report(results))
    raise typer.Exit(exit_code(results))


class _Console:
    """Shows how far a run is, one line per stage and per tenth of a long stage."""

    def __init__(self):
        self._tenth = 0

    def stage_started(self, stage: str) -> None:
        self._tenth = 0
        typer.echo(f"{stage}...")

    def stage_finished(self, outcome: StageOutcome) -> None:
        detail = f" - {outcome.message}" if outcome.message else ""
        typer.echo(f"{outcome.stage}: {outcome.action}{detail}")
        if outcome.fix:
            typer.echo(f"    Fix: {outcome.fix}")

    def progress(self, fraction: float) -> None:
        if int(fraction * 10) > self._tenth:
            self._tenth = int(fraction * 10)
            typer.echo(f"    {self._tenth * 10}%")


def _runner(video: str, once: VideoDetails, pause: bool) -> Runner:
    settings = SettingsStore(PROJECT_ROOT / CONFIG_FILE.name)
    contexts = VideoContexts(PROJECT_ROOT, PROJECT_ROOT / CHARACTERS_FOLDER, settings)
    console = _Console()
    try:
        video_dir = videos_dir(settings.load(), PROJECT_ROOT) / video
        if read_details(video_dir).kind == "layered":
            raise AppError("This video has several characters", "Make it in the app")
        context = contexts.build(video_dir, once)
        refuse_unready(context)
    except AppError as error:
        typer.echo(str(error))
        if error.fix:
            typer.echo(f"    Fix: {error.fix} ({video_dir})")
        raise typer.Exit(2) from error
    context = replace(context, log=typer.echo, progress=console.progress)
    return Runner(
        pipeline_for(context.puppet_dir),
        build_registry(),
        context,
        pause_for_approval=pause,
        observer=console,
    )


def _changes(section: str, **values: str | int | None) -> dict:
    """Settings given on the command line, for this run only."""
    given = {name: value for name, value in values.items() if value is not None}
    return {section: given} if given else {}


@app.command()
def make(
    video: VideoArgument,
    character: CharacterOption = None,
    from_stage: Annotated[
        str | None, typer.Option("--from", help="Forget this stage and all later ones first")
    ] = None,
    only: Annotated[str | None, typer.Option(help="Run just this stage again")] = None,
    body: Annotated[str | None, typer.Option(help="3D: how much to show: full or torso")] = None,
    background: Annotated[
        str | None,
        typer.Option(help="transparent, green or blue; the last two make a finished video"),
    ] = None,
    camera_angle: Annotated[
        int | None,
        typer.Option(help="3D: degrees to the side; above 0 to the character's own left"),
    ] = None,
    camera_moves: Annotated[
        str | None, typer.Option(help="3D: still, gentle or dynamic (cuts between angles)")
    ] = None,
    looks_at: Annotated[
        str | None, typer.Option(help="3D: camera, or screen (straight ahead, past the camera)")
    ] = None,
    microphone: Annotated[
        bool | None,
        typer.Option(help="3D: one on an arm in front of the character, who stays on the spot"),
    ] = None,
    corner: Annotated[
        str | None,
        typer.Option(help="3D: 'bottom right', 'top left' ...: a small box there"),
    ] = None,
    export: Annotated[
        str | None,
        typer.Option(help="A transparent video: video, file, resolve-new or resolve-open"),
    ] = None,
    no_pause: Annotated[bool, typer.Option(help="Do not stop for approval")] = False,
) -> None:
    """Run every stage of a video that is out of date."""
    overrides = _changes(
        "performance",
        body=body,
        background=background,
        camera_angle=camera_angle,
        camera_moves=camera_moves,
        looks_at=looks_at,
        microphone=microphone,
        corner=corner,
    ) | _changes("export", mode=export)
    once = VideoDetails(character=character, overrides=overrides)
    runner = _runner(video, once, not no_pause)
    try:
        report = runner.run(from_stage=from_stage, only=only)
    except (KeyError, ValueError) as error:
        typer.echo(str(error).strip("'\""))
        raise typer.Exit(2) from error
    waiting = next((o.stage for o in report.outcomes if o.action == AWAITING_APPROVAL), None)
    if waiting:
        typer.echo(f"    Look at the plan, then run: characteranimator approve {video} {waiting}")
    raise typer.Exit(1 if report.failed else 0)


@app.command()
def approve(
    video: VideoArgument,
    stage: Annotated[str, typer.Argument()],
    character: CharacterOption = None,
) -> None:
    """Approve a stage that paused for review, so the next `make` carries on."""
    try:
        _runner(video, VideoDetails(character=character), True).approve(stage)
    except ValueError as error:
        typer.echo(str(error))
        raise typer.Exit(2) from error
    typer.echo(f"{stage}: approved")


def _show(findings: list[Finding]) -> None:
    for finding in findings:
        typer.echo(f"{finding.level.upper()}: {finding.message}")
        if finding.fix:
            typer.echo(f"    Fix: {finding.fix}")


@character_app.command("check")
def character_check(
    model: Annotated[Path, typer.Argument(help="A .glb file")],
) -> None:
    """Say whether a 3D model can talk and act, and what would make it better."""
    if not model.is_file():
        typer.echo(f"{model} does not exist")
        raise typer.Exit(2)
    findings = check_character(model)
    _show(findings)
    if not findings:
        typer.echo("This character can do everything.")
    raise typer.Exit(1 if any(f.level == "error" for f in findings) else 0)


@character_app.command("add")
def character_add(
    model: Annotated[Path, typer.Argument(help="A .glb file")],
    name: Annotated[str, typer.Option(help="What to call it; the file's name if left out")] = "",
) -> None:
    """Copy a 3D model into your characters, ready to use in a video."""
    library = CharacterLibrary(
        PROJECT_ROOT / CHARACTERS_FOLDER, {CharacterKind.MODEL: check_character}
    )
    try:
        added = library.add_model(model, name)
    except AppError as error:
        typer.echo(str(error))
        if error.fix:
            typer.echo(f"    Fix: {error.fix}")
        raise typer.Exit(1) from error
    _show(library.check(added.id))
    typer.echo(f"Added. Use it with: --character {added.id}")


@puppet_app.command("check")
def puppet_check(
    folder: Annotated[Path, typer.Argument(help="A puppet folder (has a rig.json)")],
    allow_small: Annotated[
        bool, typer.Option(help="Accept a canvas below 896 x 1200, with a warning")
    ] = False,
) -> None:
    """Check that a puppet is complete, sharp enough, and ready to animate."""
    findings = check_puppet(folder, output_settings(load_config()), allow_small=allow_small)
    for finding in findings:
        typer.echo(f"[{finding.level.upper()}] {finding.message}")
        if finding.fix:
            typer.echo(f"    Fix: {finding.fix}")
    errors = sum(f.level == "error" for f in findings)
    if not findings:
        typer.echo("The puppet is ready.")
    raise typer.Exit(1 if errors else 0)


@puppet_app.command("key")
def puppet_key(
    source: Annotated[Path, typer.Argument(help="An image, or a folder of images")],
    output: Annotated[Path, typer.Argument(help="Where the transparent PNGs go")],
    key: Annotated[str, typer.Option(help="auto, green or magenta")] = "auto",
    overwrite: Annotated[bool, typer.Option(help="Replace existing results")] = False,
) -> None:
    """Turn pictures on a flat green or magenta background into transparent PNGs."""
    if key not in ("auto", "green", "magenta"):
        typer.echo("--key must be auto, green or magenta")
        raise typer.Exit(2)
    if not source.exists():
        typer.echo(f"{source} does not exist")
        raise typer.Exit(2)
    report = key_folder(source, output, key, overwrite, log=typer.echo)
    if report.sizes_differ:
        typer.echo(f"WARNING: images have different sizes: {sorted(report.sizes)}")
        typer.echo("    Fix: all pictures of one puppet must be exactly the same size")
    if not (report.keyed or report.skipped or report.failures):
        typer.echo("No images found.")
        raise typer.Exit(2)
    raise typer.Exit(1 if report.failures else 0)


@app.command()
def preview(video: VideoArgument, character: CharacterOption = None) -> None:
    """Draw a small 540p preview with the voice, to check the motion and sync quickly."""
    runner = _runner(video, VideoDetails(character=character), True)
    try:
        output = render_preview(runner.context, output_settings(runner.context.config))
    except StageError as error:
        typer.echo(str(error))
        if error.fix:
            typer.echo(f"    Fix: {error.fix}")
        raise typer.Exit(1) from error
    typer.echo(f"Preview written: {output}")
