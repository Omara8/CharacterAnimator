"""Makes a whole voice track from a script, one sentence at a time."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import soundfile

from characteranimator.config import VoiceSettings
from characteranimator.core.temporary import work_folder
from characteranimator.voices.assembly import SpokenLine, join_lines
from characteranimator.voices.choice import build_request, choose_model
from characteranimator.voices.conversion import SoundConverter
from characteranimator.voices.engine import (
    Speech,
    VoiceEngine,
    VoiceError,
    VoiceModel,
    VoiceRequest,
)
from characteranimator.voices.mastering import Loudness, LoudnessMaster
from characteranimator.voices.sentences import Line, split_script

LONGEST_SAMPLE_SECONDS = 20  # voice models copy a longer one badly, or not at all


@dataclass(frozen=True)
class GeneratedVoice:
    model: VoiceModel
    lines: int
    loudness: Loudness


class VoiceGenerator:
    def __init__(
        self,
        engine: VoiceEngine,
        converter: SoundConverter,
        master: LoudnessMaster,
        hear: Callable[[Path], str],
        log: Callable[[str], None],
    ):
        """`hear` gives the words said in a sound file."""
        self._engine = engine
        self._converter = converter
        self._master = master
        self._hear = hear
        self._log = log

    def generate(
        self, script: str, settings: VoiceSettings, base_folder: Path, target: Path
    ) -> GeneratedVoice:
        """Speak `script` into `target`. A relative sample path starts at `base_folder`."""
        lines = split_script(script)
        if not lines:
            raise VoiceError("The script has no words to speak", "Write some text in script.txt")
        model = choose_model(settings, self._engine)
        request = build_request(settings, model, self._engine, base_folder)
        with work_folder() as folder:
            track = self._speak_all(lines, self._with_ready_sample(request, Path(folder)))
            raw = Path(folder) / "raw.wav"
            soundfile.write(raw, track.samples, track.sample_rate, subtype="FLOAT")
            if settings.speed != 1 and not model.sets_speed:
                raw = self._at_speed(raw, settings.speed)
            loudness = self._master.master(raw, target, settings.loudness_lufs)
        return GeneratedVoice(model, len(lines), loudness)

    def _at_speed(self, sound: Path, speed: float) -> Path:
        """The sound made faster or slower, at the same pitch."""
        changed = sound.with_name("other-speed.wav")
        self._converter.convert(sound, changed, _speed_filters(speed))
        return changed

    def _with_ready_sample(self, request: VoiceRequest, folder: Path) -> VoiceRequest:
        """Convert the sample, as not every kind of file can be read, and find out its words."""
        if request.sample is None:
            return request
        converted = folder / "sample.wav"
        self._converter.convert(request.sample, converted)
        seconds = soundfile.info(converted).duration
        if seconds > LONGEST_SAMPLE_SECONDS:
            raise VoiceError(
                f"The voice sample is {seconds:.0f} seconds long, which is too long",
                f"Choose a sound file of 5 to {LONGEST_SAMPLE_SECONDS} seconds",
            )
        words = request.sample_text or self._hear(converted)
        return replace(request, sample=converted, sample_text=words)

    def _speak_all(self, lines: list[Line], request: VoiceRequest) -> Speech:
        spoken = []
        sounds = self._engine.speak_lines([line.text for line in lines], request)
        for number, line in enumerate(lines, start=1):
            self._log(f"voice: speaking part {number} of {len(lines)}")
            speech = next(sounds)
            spoken.append(SpokenLine(speech, line.ends_paragraph))
        return join_lines(spoken)


def _speed_filters(speed: float) -> str:
    """FFmpeg's `atempo` goes from 0.5 up, so a slower speed takes two steps."""
    return f"atempo=0.5,atempo={speed / 0.5:.4f}" if speed < 0.5 else f"atempo={speed:.4f}"
