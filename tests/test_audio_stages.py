import json

import numpy as np
import pytest
import soundfile

from characteranimator.config import PROJECT_ROOT
from characteranimator.core.stage import StageContext, StageError
from characteranimator.core.tools import locate
from characteranimator.stages.timing_analyzer import TimingAnalyzer
from characteranimator.stages.voice_source import VoiceSource
from characteranimator.transcribing.recogniser import Transcript
from characteranimator.transcribing.timing import HeardWord


def context(video_dir):
    return StageContext(
        video_dir=video_dir,
        project_root=PROJECT_ROOT,
        config={},
        tool_paths={},
        log=lambda _message: None,
    )


def write_recording(path, seconds=2.0, sample_rate=22050):
    t = np.arange(int(seconds * sample_rate)) / sample_rate
    wave = 0.3 * np.sin(2 * np.pi * 220 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t))
    soundfile.write(path, wave.astype("float32"), sample_rate, subtype="PCM_16")


def test_voice_stage_converts_a_recording_to_48k_pcm(tmp_path):
    write_recording(tmp_path / "recording.wav", seconds=2.0, sample_rate=22050)
    result = VoiceSource().run(context(tmp_path))
    info = soundfile.info(tmp_path / "voice.wav")
    assert (info.samplerate, info.subtype) == (48000, "PCM_16")
    assert info.duration == pytest.approx(2.0, abs=0.02)
    assert result.metrics["source"] == "recording.wav"


def test_voice_stage_without_a_recording_says_what_to_do(tmp_path):
    with pytest.raises(StageError) as error:
        VoiceSource().run(context(tmp_path))
    assert "recording.wav" in error.value.fix


def test_voice_stage_reports_an_unreadable_recording(tmp_path):
    (tmp_path / "recording.wav").write_bytes(b"this is not audio")
    with pytest.raises(StageError, match="Could not convert"):
        VoiceSource().run(context(tmp_path))


class FakeHearing(TimingAnalyzer):
    def __init__(self, heard):
        self.heard = heard

    def transcribe(self, _context, _samples):
        return Transcript(self.heard, "en")


def prepare_timing(tmp_path, script_text):
    write_recording(tmp_path / "recording.wav", seconds=3.0)
    VoiceSource().run(context(tmp_path))
    (tmp_path / "script.txt").write_text(script_text, encoding="utf-8")


@pytest.mark.skipif(
    locate("rhubarb", None, PROJECT_ROOT) is None, reason="Rhubarb is not installed"
)
def test_timing_stage_writes_words_and_mouth_cues(tmp_path):
    prepare_timing(tmp_path, "[smug] hello there [angry] friend")
    heard = [
        HeardWord("hello", 0.2, 0.6),
        HeardWord("there", 0.7, 1.1),
        HeardWord("friend", 1.5, 2.0),
    ]
    result = FakeHearing(heard).run(context(tmp_path))
    words = json.loads((tmp_path / "words.json").read_text(encoding="utf-8"))
    assert [(w["word"], w["tag"], w["start"], w["end"]) for w in words] == [
        ("hello", "smug", 0.2, 0.6),
        ("there", "smug", 0.7, 1.1),
        ("friend", "angry", 1.5, 2.0),
    ]
    cues = json.loads((tmp_path / "mouth_cues.json").read_text(encoding="utf-8"))["mouthCues"]
    assert cues
    assert {cue["value"] for cue in cues} <= set("ABCDEFGHX")
    assert result.metrics["words"] == 3
    assert result.metrics["estimated"] == []


def test_timing_stage_stops_when_the_script_cannot_be_aligned(tmp_path):
    prepare_timing(tmp_path, "one two three four five six seven eight nine ten")
    with pytest.raises(StageError, match="not found in the recording"):
        FakeHearing([HeardWord("one", 0.1, 0.3)]).run(context(tmp_path))


def test_timing_stage_reports_a_script_without_words(tmp_path):
    prepare_timing(tmp_path, "[smug]")
    with pytest.raises(StageError, match="no words"):
        FakeHearing([]).run(context(tmp_path))
