"""The sound stage: what is heard in the finished video, and where. Filming is not repeated for it.

`voice.wav` is never touched. The mouth follows it, and going back to the usual voice needs it.
"""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import soundfile

from characteranimator.character_kind import CharacterKind, kind_of
from characteranimator.config import (
    output_settings,
    performance_settings,
    sound_settings,
    voice_settings,
)
from characteranimator.core.checkpoint import CheckpointStore
from characteranimator.core.encoder import new_sound_arguments, silent_arguments
from characteranimator.core.sound_track import has_sound_track
from characteranimator.core.stage import Stage, StageContext, StageResult
from characteranimator.core.temporary import work_folder
from characteranimator.sound.changer import change_voice
from characteranimator.sound.effects import VoiceEffects
from characteranimator.stages.acting import PLAN_FILE
from characteranimator.stages.common import (
    SOUND_FILE,
    VOICE_FILE,
    find_tool,
    replace_file,
    run_ffmpeg,
)

SOUND_STEP, EXPORT_STEP = "sound", "export"
SEE_THROUGH_FILM, SCENE_FILM = "avatar.mov", "video.mp4"
EFFECTS_SETTING = "voice_effects"


def chosen_effects(config: dict) -> VoiceEffects:
    return VoiceEffects.model_validate(config.get(EFFECTS_SETTING) or {})


class FinishedSound(Stage):
    """Once a video had a voice preset or sound inside, this step always looks after its sound:
    without them it puts the untouched voice back."""

    requirements = ("cmd:ffmpeg", "python:soundfile")

    def applies(self, context: StageContext) -> bool:
        changes = not chosen_effects(context.config).change_nothing
        return changes or _wants_sound_inside(context) or _ran_before(context.video_dir)

    def run(self, context: StageContext) -> StageResult:
        effects = chosen_effects(context.config)
        sound = context.video_dir / SOUND_FILE

        def report(done: float) -> None:
            context.check_stop()
            context.progress(done)

        draft = sound.with_name(f"draft-{sound.name}")
        try:
            _write_changed(context, effects, draft, report)
            replace_file(draft, sound)
        finally:
            draft.unlink(missing_ok=True)
        _put_into_film(context, sound)
        # What was handed over has the former sound.
        CheckpointStore(context.video_dir).archive(EXPORT_STEP)
        context.log(f"sound: wrote {sound.name}")
        return StageResult(
            metrics={
                "changed": not effects.change_nothing,
                "inside": _wants_sound_inside(context),
            }
        )


def change_voice_in(context: StageContext, film: Path, effects: VoiceEffects) -> None:
    """Give a film that has the untouched voice the changed one."""
    with work_folder() as folder:
        changed = Path(folder) / SOUND_FILE
        _write_changed(context, effects, changed, lambda _done: context.check_stop())
        _give_sound(context, film, changed)


def _wants_sound_inside(context: StageContext) -> bool:
    """Only a see-through video can be without it."""
    is_see_through = performance_settings(context.config).is_transparent
    return is_see_through and sound_settings(context.config).inside


def _ran_before(video_dir: Path) -> bool:
    """Also after an interruption, or when its checkpoint was put away to run it again."""
    store = CheckpointStore(video_dir)
    return (
        (video_dir / SOUND_FILE).is_file()
        or (store.folder / f"{SOUND_STEP}.json").is_file()
        or any(store.history.glob(f"{SOUND_STEP}-*.json"))
    )


def _write_changed(
    context: StageContext,
    effects: VoiceEffects,
    target: Path,
    report: Callable[[float], None],
) -> None:
    voice = context.video_dir / VOICE_FILE
    if effects.change_nothing:
        shutil.copyfile(voice, target)
        return
    samples, rate = soundfile.read(voice, dtype="float32", always_2d=True)
    loudness = voice_settings(context.config).loudness_lufs
    changed = change_voice(samples.mean(axis=1), rate, effects, report, loudness)
    soundfile.write(target, changed, rate, subtype="PCM_16")


def _put_into_film(context: StageContext, sound: Path) -> None:
    """A puppet's video on a plain colour gets its sound when it is handed over."""
    see_through = context.video_dir / SEE_THROUGH_FILM
    if not performance_settings(context.config).is_transparent:
        if _is_model(context):
            _give_sound(context, context.video_dir / SCENE_FILM, sound)
    elif _wants_sound_inside(context):
        _give_sound(context, see_through, sound)
    elif has_sound_track(see_through):
        _rewrite(context, see_through, lambda draft: silent_arguments(see_through, draft))


def _give_sound(context: StageContext, film: Path, sound: Path) -> None:
    seconds, starts_s = _times(context, sound)

    def arguments(draft: Path) -> list[str]:
        return new_sound_arguments(film, sound, seconds, starts_s, draft)

    _rewrite(context, film, arguments)


def _rewrite(context: StageContext, film: Path, arguments: Callable[[Path], list[str]]) -> None:
    """Replaces a film only when its new version is complete."""
    draft = film.with_name(f"draft-{film.name}")
    try:
        ffmpeg = find_tool(context, "ffmpeg")
        run_ffmpeg(ffmpeg, arguments(draft), f"change the sound of {film.name}")
        replace_file(draft, film)
    finally:
        draft.unlink(missing_ok=True)


def _times(context: StageContext, sound: Path) -> tuple[float, float]:
    """How long the pictures last, and when the voice starts in them, in seconds."""
    if _is_model(context):
        plan = json.loads((context.video_dir / PLAN_FILE).read_text(encoding="utf-8"))
        return round(plan["duration"] * plan["fps"]) / plan["fps"], plan["lead_s"]
    fps = output_settings(context.config).fps
    return round(soundfile.info(sound).duration * fps) / fps, 0.0


def _is_model(context: StageContext) -> bool:
    return kind_of(context.puppet_dir) is CharacterKind.MODEL
