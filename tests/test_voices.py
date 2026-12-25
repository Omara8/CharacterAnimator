from dataclasses import replace

import numpy as np
import pytest
import soundfile

from characteranimator.config import PROJECT_ROOT, VoiceSettings
from characteranimator.core.stage import StageContext, StageError
from characteranimator.stages import voice_source
from characteranimator.stages.common import find_tool
from characteranimator.stages.voice_source import VoiceSource
from characteranimator.voices.assembly import (
    LINE_LEVEL,
    PARAGRAPH_PAUSE_SECONDS,
    SENTENCE_PAUSE_SECONDS,
    START_PAUSE_SECONDS,
    SpokenLine,
    join_lines,
    tidy_line,
)
from characteranimator.voices.choice import build_request, choose_model
from characteranimator.voices.conversion import SoundConverter
from characteranimator.voices.engine import (
    Speech,
    Voice,
    VoiceEngine,
    VoiceError,
    VoiceModel,
)
from characteranimator.voices.licences import CommercialUse, licence_for
from characteranimator.voices.mastering import LoudnessMaster
from characteranimator.voices.sentences import Line, split_script

RATE = 24000


def tone(seconds, level=0.3, silence=0.0):
    t = np.arange(round(seconds * RATE)) / RATE
    quiet = np.zeros(round(silence * RATE))
    return Speech(np.concatenate([quiet, level * np.sin(2 * np.pi * 220 * t), quiet]), RATE)


class FakeEngine(VoiceEngine):
    def __init__(self):
        self.spoken = []
        self.sample_existed = False

    def list_models(self):
        return [
            VoiceModel(
                "omnivoice",
                "OmniVoice",
                licence_for("omnivoice"),
                True,
                is_default=True,
                can_copy_voices=True,
            ),
            VoiceModel(
                "kittentts", "Kitten", licence_for("kittentts"), True, can_copy_voices=False
            ),
            VoiceModel("voxcpm2", "Vox", licence_for("voxcpm2"), False, note="not installed"),
        ]

    def list_voices(self):
        return [Voice("mine", "My voice")]

    def speak(self, text, request):
        self.spoken.append((text, request))
        self.sample_existed = bool(request.sample and request.sample.is_file())
        return tone(1.0, silence=0.2)


# --- splitting the script ---------------------------------------------------------------------


def test_script_is_split_into_sentences_and_paragraphs_without_tags():
    script = (
        "[smug] I finally bought\nthis camera today. [cringe] Then I opened the big box!\n\n"
        "Bye now, my friends."
    )
    assert split_script(script) == [
        Line("I finally bought this camera today.", False),
        Line("Then I opened the big box!", True),
        Line("Bye now, my friends.", True),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "I met Dr. Smith in the city yesterday.",
        "It was, well... maybe not what I expected.",
        "There was no battery. No card. Nothing.",
        "It costs 3.50 for every single one.",
    ],
)
def test_text_that_should_be_spoken_in_one_go(text):
    assert [line.text for line in split_script(text)] == [text]


def test_closing_quotes_stay_with_their_sentence():
    lines = split_script('He said "this will never work." And then he walked out.')
    assert lines[0].text == 'He said "this will never work."'


def test_a_script_of_only_tags_and_marks_has_no_lines():
    assert split_script("[smug] ... \n\n [angry]") == []


# --- putting the lines together ---------------------------------------------------------------


def test_silence_is_trimmed_and_levels_are_evened():
    quiet, loud = (tidy_line(tone(1.0, level, silence=0.5)) for level in (0.02, 0.8))
    assert len(quiet) / RATE == pytest.approx(1.08, abs=0.03)
    for samples in (quiet, loud):
        middle = samples[RATE // 4 : RATE // 2]
        assert np.sqrt(np.mean(middle**2)) == pytest.approx(LINE_LEVEL, rel=0.05)


def test_pauses_are_longer_between_paragraphs():
    lines = [SpokenLine(tone(1.0), False), SpokenLine(tone(1.0), True)]
    pauses = START_PAUSE_SECONDS + SENTENCE_PAUSE_SECONDS + PARAGRAPH_PAUSE_SECONDS
    joined = join_lines(lines)
    assert len(joined.samples) / RATE == pytest.approx(2.0 + pauses, abs=0.01)


def test_a_silent_line_is_an_error():
    with pytest.raises(VoiceError, match="silence"):
        tidy_line(Speech(np.zeros(RATE), RATE))


def test_a_track_too_short_to_measure_is_an_error(tmp_path):
    ffmpeg = find_tool(context(tmp_path), "ffmpeg")
    soundfile.write(tmp_path / "short.wav", tone(0.1).samples, RATE)
    with pytest.raises(VoiceError, match="too short"):
        LoudnessMaster(ffmpeg, SoundConverter(ffmpeg)).measure(tmp_path / "short.wav")


# --- choosing a model and a voice -------------------------------------------------------------


def test_the_programs_own_choice_is_used_when_no_model_is_set():
    assert choose_model(VoiceSettings(voice="mine"), FakeEngine()).id == "omnivoice"


@pytest.mark.parametrize(
    ("model", "message"), [("nope", "no voice model called"), ("voxcpm2", "not installed")]
)
def test_an_unusable_model_is_an_error(model, message):
    with pytest.raises(VoiceError, match=message):
        choose_model(VoiceSettings(model=model), FakeEngine())


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"voice": "ghost"}, "no saved voice"),
        ({"sample": "ghost.wav"}, "not found"),
        ({"voice": "mine", "sample": "a.wav"}, "Both"),
        ({"model": "kittentts", "voice": "mine"}, "only has its own voices"),
        ({"model": "omnivoice"}, "No voice is chosen"),
    ],
)
def test_a_voice_that_cannot_work_is_an_error(tmp_path, settings, message):
    engine = FakeEngine()
    chosen = VoiceSettings(**settings)
    with pytest.raises(VoiceError, match=message):
        build_request(chosen, choose_model(chosen, engine), engine, tmp_path)


def test_a_language_the_model_does_not_speak_is_an_error(tmp_path):
    engine = FakeEngine()
    model = replace(engine.list_models()[0], languages=("English", "German"))
    for language in ("german", "English"):
        settings = VoiceSettings(voice="mine", language=language)
        assert build_request(settings, model, engine, tmp_path).language == language
    with pytest.raises(VoiceError, match="does not speak Arabic") as error:
        build_request(VoiceSettings(voice="mine", language="Arabic"), model, engine, tmp_path)
    assert "English, German" in error.value.fix


def test_licences():
    assert licence_for("omnivoice").commercial_use is CommercialUse.NO
    assert licence_for("omnivoice").warning
    assert licence_for("voxcpm2").commercial_use is CommercialUse.YES
    assert licence_for("qwen3-tts-1.7b").commercial_use is CommercialUse.YES
    assert not licence_for("voxcpm2").warning
    assert licence_for("something new").commercial_use is CommercialUse.UNKNOWN


# --- the stage --------------------------------------------------------------------------------


def context(video_dir, voice=None):
    return StageContext(
        video_dir=video_dir,
        project_root=PROJECT_ROOT,
        config={"voice": voice or {}},
        tool_paths={},
        log=lambda _message: None,
    )


def test_stage_speaks_the_script_and_reports_it(tmp_path):
    (tmp_path / "script.txt").write_text(
        "[smug] This is the first sentence. [angry] This is the second sentence.", encoding="utf-8"
    )
    sample = tmp_path / "me.wav"
    soundfile.write(sample, tone(1.0).samples, RATE)
    engine = FakeEngine()
    settings = {"sample": str(sample), "sample_text": "hello", "loudness_lufs": -18}
    result = VoiceSource(engine).run(context(tmp_path, settings))

    info = soundfile.info(tmp_path / "voice.wav")
    assert (info.samplerate, info.subtype, info.channels) == (48000, "PCM_16", 1)
    assert [text for text, _ in engine.spoken] == [
        "This is the first sentence.",
        "This is the second sentence.",
    ]
    assert engine.sample_existed
    assert engine.spoken[0][1].sample_text == "hello"
    assert result.metrics["source"] == "generated"
    assert result.metrics["model"] == "omnivoice"
    assert result.metrics["commercial_use"] == "no"
    assert result.metrics["loudness_lufs"] == pytest.approx(-18, abs=0.3)
    assert result.metrics["peak_db"] <= -1.5
    assert "non-commercial" in result.warnings[0]


@pytest.mark.parametrize("speed", [0.4, 0.8, 1.6])
def test_a_model_without_a_speed_of_its_own_is_sped_up_afterwards(tmp_path, speed):
    class OneSpeed(FakeEngine):
        def list_models(self):
            return [replace(model, sets_speed=False) for model in super().list_models()]

    (tmp_path / "script.txt").write_text("This is the first sentence.", encoding="utf-8")
    seconds = []
    for settings in ({"voice": "mine"}, {"voice": "mine", "speed": speed}):
        VoiceSource(OneSpeed()).run(context(tmp_path, settings))
        seconds.append(soundfile.info(tmp_path / "voice.wav").duration)
    assert seconds[0] / seconds[1] == pytest.approx(speed, rel=0.05)


def test_a_recording_wins_over_a_generated_voice(tmp_path):
    (tmp_path / "script.txt").write_text("Hello there, my friend.", encoding="utf-8")
    soundfile.write(tmp_path / "recording.wav", tone(1.0).samples, RATE)
    engine = FakeEngine()
    result = VoiceSource(engine).run(context(tmp_path, {"voice": "mine"}))
    assert result.metrics["source"] == "recording.wav"
    assert not engine.spoken


def test_a_chosen_voice_without_a_script_says_what_to_do(tmp_path):
    with pytest.raises(StageError, match="no script") as error:
        VoiceSource(FakeEngine()).run(context(tmp_path, {"voice": "mine"}))
    assert "script.txt" in error.value.fix


def test_the_words_of_a_sample_are_heard_when_they_are_not_written_down(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_source, "words_in_sample", lambda *_: "what I said")
    (tmp_path / "script.txt").write_text("This is the first sentence.", encoding="utf-8")
    soundfile.write(tmp_path / "me.wav", tone(1.0).samples, RATE)
    engine = FakeEngine()
    VoiceSource(engine).run(context(tmp_path, {"sample": str(tmp_path / "me.wav")}))
    assert engine.spoken[0][1].sample_text == "what I said"


def test_a_sample_that_is_too_long_is_refused(tmp_path):
    (tmp_path / "script.txt").write_text("This is the first sentence.", encoding="utf-8")
    soundfile.write(tmp_path / "me.wav", tone(21.0).samples, RATE)
    settings = {"sample": str(tmp_path / "me.wav"), "sample_text": "hello"}
    with pytest.raises(VoiceError, match="21 seconds"):
        VoiceSource(FakeEngine()).run(context(tmp_path, settings))
