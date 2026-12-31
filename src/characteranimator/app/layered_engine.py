"""Makes the layers of a video with several characters, one after the other, never two at once."""

import traceback
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from threading import Event

import soundfile

from characteranimator.app.conversation_sound import lay_out, read_spoken_part
from characteranimator.app.engine import VideoMaker
from characteranimator.app.errors import AppError
from characteranimator.app.job_events import JobRequest
from characteranimator.app.job_hooks import JobHooks, StopRequested
from characteranimator.app.layer_files import LayerFiles
from characteranimator.app.layered_videos import LayeredVideos
from characteranimator.app.line_voices import LineVoices, SpokenLine
from characteranimator.app.shared_script import (
    Line,
    cut_text,
    have_cues,
    refuse_problems,
    script_of,
)
from characteranimator.app.turns import Slot, schedule, total_seconds
from characteranimator.app.video_file import SCRIPT_FILE
from characteranimator.app.videos import recording_in
from characteranimator.core.runner import (
    AWAITING_APPROVAL,
    FAILED,
    RAN,
    UP_TO_DATE,
    RunReport,
    StageOutcome,
)
from characteranimator.core.stage import StageContext, StageError
from characteranimator.core.temporary import work_folder
from characteranimator.script import spoken_words
from characteranimator.voices.conversion import SAMPLE_RATE

ALL_LAYERS = "layers"  # stands for the whole video in a report
REST_S = 5.0  # for the graphics card, after a layer was filmed
STOP_CHECK_S = 0.2


class LayeredEngine:
    def __init__(
        self,
        layered: LayeredVideos,
        maker: VideoMaker,
        context_of: Callable[[Path], StageContext],
        voices: LineVoices,
        rest_s: float = REST_S,
    ):
        """`context_of` gives the settings and the character for the folder of a layer."""
        self._layered = layered
        self._maker = maker
        self._context_of = context_of
        self._voices = voices
        self._rest_s = rest_s

    def run(self, request: JobRequest, hooks: JobHooks) -> RunReport:
        """Make the layer that is asked for, or all of them. One that fails stops no other.

        The report has one outcome for each layer. When some failed, the last one sums it up.
        """
        layers = self._layered.layers(request.video).names()
        wanted = [request.layer] if request.layer else layers
        if not wanted:
            raise AppError("This video has no layers yet", "Add a layer for each character")
        if self._layered.writing(request.video) == "together":
            self._share_out(request.video, hooks)
        outcomes = []
        for number, layer in enumerate(wanted, start=1):
            hooks.check_stop()
            hooks.layer_started(layer, number, len(wanted))
            outcome = self._make(replace(request, layer=layer), hooks)
            hooks.layer_finished(layer, outcome.message, outcome.fix)
            outcomes.append(outcome)
            if outcome.action == RAN and number < len(wanted) and not request.preview:
                self._rest(hooks)
        return _report(outcomes, self._layered.speaker_names(request.video))

    def approve(self, video: str, layer: str, stage: str) -> None:
        folder = self._layered.layers(video).folder(layer)
        self._maker.approve(self._context_of(folder), stage)

    def _make(self, request: JobRequest, hooks: JobHooks) -> StageOutcome:
        try:
            folder = self._layered.layers(request.video).folder(request.layer)
            self._refuse_silent(request, folder)
            report = self._maker.make(self._context_of(folder), request, hooks)
        except StopRequested:
            raise
        except (AppError, StageError) as error:
            return StageOutcome(request.layer, FAILED, str(error), error.fix)
        except Exception as error:
            hooks.log(traceback.format_exc())
            message = f"Something unexpected went wrong: {error}"
            return StageOutcome(request.layer, FAILED, message, "Try to make this layer again")
        last = report.outcomes[-1]
        if last.action == AWAITING_APPROVAL:
            return last
        if last.action == FAILED:
            return replace(last, stage=request.layer)
        has_run = any(outcome.action == RAN for outcome in report.outcomes)
        return StageOutcome(request.layer, RAN if has_run else UP_TO_DATE)

    def _refuse_silent(self, request: JobRequest, folder: Path) -> None:
        if (folder / SCRIPT_FILE).is_file() or recording_in(folder):
            return
        name = self._layered.speaker_names(request.video)[request.layer]
        if self._layered.writing(request.video) == "together":
            raise AppError(
                f"{name} says nothing in the script",
                "Write a line with this name, or remove the layer",
            )
        raise AppError(
            f"Nothing is written for {name} yet", "Write a script for this layer or add a recording"
        )

    def _rest(self, hooks: JobHooks) -> None:
        nothing = Event()
        for _ in range(round(self._rest_s / STOP_CHECK_S)):
            hooks.check_stop()
            nothing.wait(STOP_CHECK_S)

    # --- one script for all ------------------------------------------------------------------

    def _share_out(self, video: str, hooks: JobHooks) -> None:
        """Give every layer its part of the shared script, and its sound when there are cues.

        All of them get theirs, even when only one is made: the others then show that they no
        longer fit.
        """
        folder, layers = self._layered.folder(video), self._layered.layers(video)
        parts = {layer: self._layered.part_of(folder, layer) for layer in layers.names()}
        lines = self._layered.lines(video)
        refuse_problems(lines)
        with work_folder() as place:
            sounds: dict[str, Path] = {}
            if have_cues(lines):
                lines, sounds = self._fit(video, lines, Path(place), hooks)
            for layer, part in parts.items():
                files = LayerFiles(layers.folder(layer))
                files.give(script_of(lines, layer), sounds.get(layer), part)

    def _fit(
        self, video: str, lines: list[Line], place: Path, hooks: JobHooks
    ) -> tuple[list[Line], dict[str, Path]]:
        """Speak all lines and fit them to each other. Gives the lines with only the words that
        are heard, and one sound file for each layer that speaks, all equally long."""
        in_the_way = list(self._layered.recordings_with_cues(video).values())
        if in_the_way:
            raise AppError(in_the_way[0], "Choose a voice for this layer, or remove the cues")
        files = self._voices.speak(
            self._layered.folder(video), self._spoken_lines(video, lines), hooks
        )
        spoken = [read_spoken_part(file) for file in files]
        lengths = [len(sound) / SAMPLE_RATE for sound in spoken]
        slots = schedule([line.turn for line in lines], lengths)
        seconds = total_seconds(slots)
        sounds = {}
        for number, layer in enumerate(dict.fromkeys(line.layer for line in lines)):
            own = [
                (slot, sound)
                for line, slot, sound in zip(lines, slots, spoken, strict=True)
                if line.layer == layer
            ]
            sounds[layer] = place / f"{number}.wav"
            soundfile.write(sounds[layer], lay_out(own, seconds), SAMPLE_RATE, subtype="PCM_16")
        heard = [_heard(*each) for each in zip(lines, slots, lengths, strict=True)]
        return heard, sounds

    def _spoken_lines(self, video: str, lines: list[Line]) -> list[SpokenLine]:
        names, layers = self._layered.speaker_names(video), self._layered.layers(video)
        contexts = {
            layer: self._context_of(layers.folder(layer))
            for layer in {line.layer for line in lines}
        }
        return [
            SpokenLine(names[line.layer], " ".join(spoken_words(line.text)), contexts[line.layer])
            for line in lines
        ]


def _heard(line: Line, slot: Slot, length: float) -> Line:
    """The line without the words that come after it was cut off."""
    if slot.fades_from is None:
        return line
    return replace(line, text=cut_text(line.text, (slot.fades_from - slot.start) / length))


def _report(outcomes: list[StageOutcome], names: dict[str, str]) -> RunReport:
    failed = [outcome for outcome in outcomes if outcome.action == FAILED]
    if not failed or len(outcomes) == 1:
        return RunReport(outcomes)
    first = failed[0]
    who = ", ".join(names[outcome.stage] for outcome in failed)
    message = f"{len(failed)} of {len(outcomes)} layers could not be made: {who}. {first.message}"
    return RunReport([*outcomes, StageOutcome(ALL_LAYERS, FAILED, message, first.fix)])
