"""Speaks every line of a shared script by itself, so that it can be measured and moved.

A spoken line stays in the video's `lines` folder. It is made again only when its words or its
voice change.
"""

import hashlib
import json
import shutil
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from pathlib import Path

from characteranimator.ai_folder import AiFolder, ai_folder
from characteranimator.app.engine import followed_by
from characteranimator.app.errors import AppError
from characteranimator.app.files import write_text_safely
from characteranimator.app.job_hooks import JobHooks
from characteranimator.app.settings_model import with_value
from characteranimator.app.video_file import SCRIPT_FILE
from characteranimator.config import speech_settings, voice_settings
from characteranimator.core.checkpoint import CheckpointStatus, CheckpointStore
from characteranimator.core.manifest import Manifest
from characteranimator.core.registry import Registry
from characteranimator.core.runner import FAILED, RAN, UP_TO_DATE, Runner, StageOutcome
from characteranimator.core.stage import StageContext
from characteranimator.stages.common import find_tool
from characteranimator.transcribing.heard_sample import words_in_sample
from characteranimator.voices.own_engine import SHARED_ENGINE

LINES_FOLDER = "lines"
SPEAKING_STEP = "lines"  # the name under which a job reports it, before the first layer
KEY_LETTERS = 24

Awake = Callable[
    [AiFolder, Callable[[str], None], Callable[[], None]], AbstractContextManager[None]
]


@dataclass(frozen=True)
class SpokenLine:
    name: str  # of the speaker, for messages
    words: str
    context: StageContext  # of the speaker's layer, whose voice is used


def hear_sample(context: StageContext, sample: Path) -> str:
    """The words that are said in a voice sample."""
    folder = ai_folder(context.config, context.project_root)
    settings = speech_settings(context.config)
    return words_in_sample(find_tool(context, "ffmpeg"), sample, settings, folder, context.log)


class LineVoices:
    def __init__(
        self,
        manifest_for: Callable[[Path | None], Manifest],
        registry: Registry,
        awake: Awake = SHARED_ENGINE.awake,
        hear: Callable[[StageContext, Path], str] = hear_sample,
    ):
        """The first step of `manifest_for` makes the voice. `awake` keeps the voice engine ready
        from the first line to the last."""
        self._manifest_for = manifest_for
        self._registry = registry
        self._awake = awake
        self._hear = hear

    def speak(self, video_folder: Path, lines: list[SpokenLine], hooks: JobHooks) -> list[Path]:
        """The sound file of each line. Those that nobody says any more are removed."""
        hooks.stage_started(SPEAKING_STEP)
        place = video_folder / LINES_FOLDER
        folders = [place / _key(line) for line in lines]
        steps = [self._voice_step(line) for line in lines]
        missing = {
            folder: line
            for folder, line, step in zip(folders, lines, steps, strict=True)
            if not _is_spoken(folder, step)
        }
        if missing:
            self._speak_all(missing, hooks)
        _remove_all_but(folders, place)
        hooks.stage_finished(StageOutcome(SPEAKING_STEP, RAN if missing else UP_TO_DATE))
        return [
            folder / step.stages[0].outputs[0] for folder, step in zip(folders, steps, strict=True)
        ]

    def _speak_all(self, missing: dict[Path, SpokenLine], hooks: JobHooks) -> None:
        """One voice after the other, because changing the voice model takes long."""
        in_order = sorted(missing.items(), key=lambda item: _voice_of(item[1]))
        context = in_order[0][1].context  # the folder of the AI files is the same for all
        folder = ai_folder(context.config, context.project_root)
        heard: dict[Path, str] = {}
        with self._awake(folder, hooks.log, hooks.check_stop):
            for number, (place, line) in enumerate(in_order, start=1):
                hooks.check_stop()
                hooks.log(f"voice: line {number} of {len(in_order)}, {line.name}")
                self._speak(place, line, heard, hooks)
                hooks.progress(number / len(in_order))

    def _speak(
        self, place: Path, line: SpokenLine, heard: dict[Path, str], hooks: JobHooks
    ) -> None:
        shutil.rmtree(place, ignore_errors=True)  # what a stopped run left
        write_text_safely(place / SCRIPT_FILE, line.words)
        context = replace(followed_by(hooks, line.context), progress=lambda _fraction: None)
        context = replace(self._with_sample_words(context, heard), video_dir=place)
        runner = Runner(self._voice_step(line), self._registry, context, pause_for_approval=False)
        outcome = runner.run().outcomes[-1]
        if outcome.action == FAILED:
            raise AppError(
                f"A line of {line.name} could not be spoken: {outcome.message}", outcome.fix
            )

    def _with_sample_words(self, context: StageContext, heard: dict[Path, str]) -> StageContext:
        """A voice sample without its words is listened to once, not again for every line."""
        voice = voice_settings(context.config)
        sample = context.project_root / voice.sample if voice.sample else None
        if sample is None or voice.sample_text or not sample.is_file():
            return context
        if sample not in heard:
            heard[sample] = self._hear(context, sample)
        config = with_value(context.config, "voice.sample_text", heard[sample])
        return replace(context, config=config)

    def _voice_step(self, line: SpokenLine) -> Manifest:
        steps = self._manifest_for(line.context.puppet_dir)
        return steps.model_copy(update={"stages": steps.stages[:1]})


def _is_spoken(folder: Path, steps: Manifest) -> bool:
    step = steps.stages[0]
    try:
        made = CheckpointStore(folder).read(step.name)
    except (ValueError, KeyError, TypeError):
        return False
    is_done = made is not None and made.status is CheckpointStatus.COMPLETED
    return is_done and all((folder / name).is_file() for name in step.outputs)


def _voice_of(line: SpokenLine) -> str:
    return json.dumps(line.context.config.get("voice"), sort_keys=True)


def _key(line: SpokenLine) -> str:
    """The same words in the same voice are one line, whoever says them."""
    content = f"{_voice_of(line)}\n{line.words}"
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:KEY_LETTERS]


def _remove_all_but(kept: list[Path], place: Path) -> None:
    for folder in set(place.iterdir()) - set(kept):
        shutil.rmtree(folder, ignore_errors=True)
