"""The quick preview of a video: what must run first, drawing it, and whether it still fits."""

from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.job_hooks import JobHooks
from characteranimator.app.settings_model import AppSettings
from characteranimator.app.stage_status import StageState
from characteranimator.app.videos import Video
from characteranimator.config import output_settings, performance_settings
from characteranimator.core.checkpoint import Checkpoint, CheckpointStatus, CheckpointStore
from characteranimator.core.manifest import Manifest
from characteranimator.core.runner import AWAITING_APPROVAL, RAN, RunReport, StageOutcome
from characteranimator.core.stage import StageContext
from characteranimator.preview import DRAWN_FROM, PREVIEW_FILE, render_preview
from characteranimator.sound.effects import READY_PRESETS, VoiceEffects
from characteranimator.stages.finished_sound import change_voice_in, chosen_effects

PREVIEW_STEP = "preview"


@dataclass(frozen=True)
class Preview:
    file: Path | None
    is_current: bool  # false when the video changed after it was made


def steps_before_filming(steps: Manifest) -> Manifest:
    """Only the steps up to the last one that makes something a preview is drawn from."""
    needed = [i for i, step in enumerate(steps.stages) if DRAWN_FROM.intersection(step.outputs)]
    return steps.model_copy(update={"stages": steps.stages[: max(needed) + 1]})


def can_be_drawn(report: RunReport, steps: Manifest) -> bool:
    """Movements that wait for approval can be drawn: a preview is how to judge them."""
    last = report.outcomes[-1]
    waits_at_the_end = last.action == AWAITING_APPROVAL and last.stage == steps.stages[-1].name
    return waits_at_the_end or not report.stopped


def draw_preview(steps: Manifest, context: StageContext, hooks: JobHooks) -> RunReport:
    hooks.stage_started(PREVIEW_STEP)
    render_preview(context, output_settings(context.config))
    effects = chosen_effects(context.config)
    if not effects.change_nothing:
        change_voice_in(context, context.video_dir / PREVIEW_FILE, effects)
    store = CheckpointStore(context.video_dir)
    made_from = {step.name: store.read(step.name) for step in steps.stages}
    store.write(
        Checkpoint(
            stage=PREVIEW_STEP,
            status=CheckpointStatus.COMPLETED,
            inputs={name: step.finished_at for name, step in made_from.items() if step},
            settings=_look(context.config, effects),
            outputs=[PREVIEW_FILE],
        )
    )
    outcome = StageOutcome(PREVIEW_STEP, RAN)
    hooks.stage_finished(outcome)
    return RunReport([outcome])


def read_preview(video: Video, settings: AppSettings) -> Preview:
    """The preview a video has, if any. `settings` are those the video uses now."""
    file = video.folder / PREVIEW_FILE
    if not file.is_file():
        return Preview(None, is_current=False)
    try:
        made = CheckpointStore(video.folder).read(PREVIEW_STEP)
    except (ValueError, KeyError, TypeError):
        made = None
    if made is None or made.settings != _look(settings.model_dump(), _effects_of(settings)):
        return Preview(file, is_current=False)
    usable = (StageState.DONE, StageState.NEEDS_APPROVAL)
    now = {
        step.stage: step.finished_at.isoformat() for step in video.stages if step.state in usable
    }
    fits = all(now.get(step) == finished for step, finished in made.inputs.items())
    return Preview(file, is_current=fits)


def _effects_of(settings: AppSettings) -> VoiceEffects:
    """A preset that is no longer there changes nothing."""
    chosen = settings.sound.preset
    preset = settings.voice_presets.get(chosen) or READY_PRESETS.get(chosen)
    return preset.effects if preset else VoiceEffects()


def _look(config: dict, effects: VoiceEffects) -> dict:
    """The settings that can be seen or heard in a preview."""
    seen = {
        "output": output_settings(config).model_dump(),
        "performance": performance_settings(config).model_dump(),
    }
    return seen if effects.change_nothing else seen | {"voice_effects": effects.model_dump()}
