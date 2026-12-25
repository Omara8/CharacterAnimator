import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

from characteranimator.ai_folder import AiFolder
from characteranimator.config import PROJECT_ROOT, SpeechSettings
from characteranimator.core.stage import StageContext, StageError
from characteranimator.doctor import speech
from characteranimator.doctor.status import Status
from characteranimator.stages import timing_analyzer
from characteranimator.stages.timing_analyzer import TimingAnalyzer
from characteranimator.transcribing import processors, transcriber
from characteranimator.transcribing.heard_text import HeardText, UnsureWord, read_heard_text
from characteranimator.transcribing.models import choose_model, find_models
from characteranimator.transcribing.mouth_cues import merge_cues
from characteranimator.transcribing.processors import (
    Processor,
    choose_processor,
    enable_card_libraries,
    find_library_folders,
)
from characteranimator.transcribing.recogniser import Transcript, join_fragments
from characteranimator.transcribing.silence import Span, measure_level, split_at_silences
from characteranimator.transcribing.spoken_forms import spoken_forms
from characteranimator.transcribing.timing import HeardWord, TimedWord
from characteranimator.transcribing.transcript_text import transcript_text
from characteranimator.transcribing.word_times import correct_times

RATE = 16000


def recording(*parts):
    """Samples made of (seconds, loudness) parts."""
    return np.concatenate(
        [
            loudness * np.sin(np.arange(round(seconds * RATE)) * 0.3).astype("float32")
            for seconds, loudness in parts
        ]
    )


def level_of(*parts):
    return measure_level(recording(*parts), RATE)


def add_model(folder_of_models, name, size=10, words=51866, config=None):
    folder = folder_of_models / name
    folder.mkdir(parents=True)
    (folder / "model.bin").write_bytes(b"0" * size)
    (folder / "config.json").write_text(json.dumps(config or {"suppress_ids_begin": []}))
    (folder / "vocabulary.json").write_text(json.dumps([""] * words))
    (folder / "tokenizer.json").touch()
    return folder


# Silence


def test_a_short_recording_is_one_piece_without_the_quiet_around_it():
    [piece] = split_at_silences(level_of((1, 0), (2, 0.5), (1, 0)), 20)
    assert (piece.start, piece.end) == pytest.approx((1.0, 3.0), abs=0.1)


def test_long_recordings_are_cut_at_the_pause():
    first, second = split_at_silences(level_of((7, 0.5), (0.6, 0), (7, 0.5)), 10)
    assert (first.end, second.start) == pytest.approx((7.0, 7.6), abs=0.1)


def test_sound_without_any_pause_is_still_cut():
    pieces = split_at_silences(level_of((25, 0.5)), 10)
    assert all(piece.end - piece.start <= 10.2 for piece in pieces)
    assert pieces[-1].end == pytest.approx(25, abs=0.1)


def test_steady_background_noise_counts_as_quiet():
    [pause] = level_of((2, 0.5), (1, 0.03), (2, 0.5)).pauses(0.5)
    assert (pause.start, pause.end) == pytest.approx((2, 3), abs=0.05)


def test_a_silent_recording_has_no_pieces():
    assert split_at_silences(level_of((3, 0)), 10) == []


# Word times


def test_words_are_moved_a_little_later():
    [first, second] = correct_times(
        [HeardWord("a", 0.5, 1.0), HeardWord("b", 1.0, 1.5)], level_of((3, 0.5))
    )
    assert (first.start, first.end, second.start) == pytest.approx((0.6, 1.1, 1.1))


@pytest.mark.parametrize("placed", [0.7, 0.9, 1.0, 1.4, 2.1, 2.3])
def test_the_first_word_after_a_pause_starts_with_its_sound(placed):
    words = [HeardWord("end.", 0.4, 0.7), HeardWord("New", placed, 2.4), HeardWord("one", 2.4, 3)]
    ended, moved, _ = correct_times(words, level_of((1, 0.5), (1, 0), (2, 0.5)))
    assert moved.start == pytest.approx(2.0, abs=0.03)
    assert ended.end == pytest.approx(1.0, abs=0.03)


def test_corrected_words_never_overlap():
    words = [HeardWord(str(i), i * 0.05, i * 0.05 + 0.05) for i in range(40)]
    fixed = correct_times(words, level_of((0.8, 0.5), (0.4, 0), (1, 0.5)))
    assert all(word.start <= word.end for word in fixed)
    assert all(a.end <= b.start + 1e-9 for a, b in zip(fixed, fixed[1:], strict=False))


def test_no_words_need_no_correcting():
    assert correct_times([], level_of((1, 0))) == []


# Split words


@pytest.mark.parametrize(
    ("pieces", "whole"),
    [
        ([" $312", ".5", " to"], [" $312.5", " to"]),
        ([" 25", "-50", "%", " of"], [" 25-50%", " of"]),
        ([" second", "-hand", " or"], [" second-hand", " or"]),
        (["你", "好"], ["你", "好"]),
    ],
)
def test_split_words_are_joined(pieces, whole):
    words = [HeardWord(text, i, i + 1) for i, text in enumerate(pieces)]
    joined = join_fragments(words)
    assert [word.text for word in joined] == whole
    assert joined[-1].end == len(pieces)


# Numbers


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("$5 million", "five million dollars"),
        ("£3bn", "three billion pounds"),
        ("1,001", "one thousand and one"),
        ("1995", "nineteen ninety five"),
        ("2005", "two thousand and five"),
        ("0", "zero"),
        ("3.05", "three point zero five"),
        ("25–50%", "twenty five to fifty per cent"),
        ("22nd", "twenty second"),
        ("— Hello!", "hello"),
        ("mp3", "mp3"),
    ],
)
def test_written_words_as_they_are_said(written, said):
    forms = spoken_forms(written.split())
    assert " ".join(word for form in forms for word in form) == said


# Mouth cues


def test_cues_are_moved_into_place_with_a_closed_mouth_between():
    pieces = [Span(0.5, 1.5), Span(2.0, 3.0)]
    cues = [
        [{"start": 0.0, "end": 1.0, "value": "B"}],
        [{"start": 0.0, "end": 0.4, "value": "C"}, {"start": 0.4, "end": 1.05, "value": "D"}],
    ]
    merged = merge_cues(pieces, cues, 4.0)
    assert [(c["start"], c["end"], c["value"]) for c in merged] == [
        (0.0, 0.5, "X"),
        (0.5, 1.5, "B"),
        (1.5, 2.0, "X"),
        (2.0, 2.4, "C"),
        (2.4, 3.0, "D"),
        (3.0, 4.0, "X"),
    ]


# Models


def test_only_complete_whisper_models_are_found_largest_first(tmp_path):
    add_model(tmp_path, "faster-whisper-small.en", size=5, words=51864)
    add_model(tmp_path, "faster-whisper-large-v3", size=50)
    add_model(tmp_path, "translator", size=90, config={"add_source_eos": True})
    (add_model(tmp_path, "faster-whisper-medium", size=70) / "model.bin").unlink()
    assert [(m.name, m.languages) for m in find_models(tmp_path)] == [
        ("faster-whisper-large-v3", "about 100 languages"),
        ("faster-whisper-small.en", "English only"),
    ]


def test_an_english_model_is_not_used_for_another_language(tmp_path):
    add_model(tmp_path, "faster-whisper-medium.en", size=50, words=51864)
    add_model(tmp_path, "faster-whisper-tiny", size=5)
    assert choose_model(SpeechSettings(), tmp_path).name.endswith("medium.en")
    assert choose_model(SpeechSettings(language="ar"), tmp_path).name.endswith("tiny")
    with pytest.raises(StageError, match="only knows English"):
        choose_model(SpeechSettings(model="medium.en", language="ar"), tmp_path)


@pytest.mark.parametrize("name", ["tiny", "faster-whisper-tiny", "Systran/faster-whisper-tiny"])
def test_a_model_can_be_chosen_by_name(tmp_path, name):
    add_model(tmp_path, "faster-whisper-large-v3", size=50)
    add_model(tmp_path, "faster-whisper-tiny", size=5)
    assert choose_model(SpeechSettings(model=name), tmp_path).size_bytes == 5


def test_a_model_can_be_chosen_by_folder(tmp_path):
    folder = add_model(tmp_path, "faster-whisper-tiny")
    assert choose_model(SpeechSettings(model=str(folder)), tmp_path / "empty").folder == folder


def test_a_model_is_found_again_after_its_folder_moved(tmp_path):
    add_model(tmp_path, "faster-whisper-tiny")
    old = str(Path("old/listening/faster-whisper-tiny"))
    assert (
        choose_model(SpeechSettings(model=old), tmp_path).folder == tmp_path / "faster-whisper-tiny"
    )


def test_a_missing_model_says_what_to_choose(tmp_path):
    with pytest.raises(StageError) as nothing_found:
        choose_model(SpeechSettings(), tmp_path)
    assert "settings" in nothing_found.value.fix
    add_model(tmp_path, "faster-whisper-tiny")
    with pytest.raises(StageError, match="'huge' was not found") as unknown_name:
        choose_model(SpeechSettings(model="huge"), tmp_path)
    assert "faster-whisper-tiny" in unknown_name.value.fix


# Graphics card or processor


def test_libraries_may_be_in_different_folders(tmp_path):
    first, second = tmp_path / "1", tmp_path / "2"
    for folder, library in ((first, "a.dll"), (second, "b.dll")):
        folder.mkdir()
        (folder / library).touch()
    assert find_library_folders(("a.dll", "b.dll"), [first, second]) == [first, second]
    assert find_library_folders(("a.dll", "c.dll"), [first, second]) == []


def test_the_ai_folder_may_hold_the_card_libraries(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(processors, "CARD_LIBRARIES", {"win32": ("a.dll",)})
    monkeypatch.setattr(processors, "_add_library_folder", lambda _folder: None)
    assert not enable_card_libraries(tmp_path)
    (tmp_path / "a.dll").touch()
    assert enable_card_libraries(tmp_path)


def test_on_linux_each_card_library_has_a_folder_of_its_own(tmp_path, monkeypatch):
    loaded = []

    def loadable(library: str) -> bool:
        loaded.append(Path(library).name)
        return Path(library).is_file()

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(processors, "_loadable", loadable)
    assert not enable_card_libraries(tmp_path)
    for file in (
        *("cublas/lib/libcublas.so.12", "cublas/lib/libcublasLt.so.12"),
        "cudnn/lib/libcudnn.so.9",
    ):
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / file).touch()
    loaded.clear()
    assert enable_card_libraries(tmp_path)
    assert loaded == [
        *("libcublas.so.12", "libcublasLt.so.12", "libcublas.so.12"),
        *("libcudnn.so.9", "libcudnn.so.9"),
    ]


def test_macos_has_no_card_libraries(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert not enable_card_libraries(tmp_path)


def test_the_settings_can_ask_for_the_processor():
    processor = choose_processor("processor", Path())
    assert not processor.is_card
    assert "settings" in processor.reason


def test_missing_card_libraries_mean_the_processor(monkeypatch):
    monkeypatch.setattr("ctranslate2.get_cuda_device_count", lambda: 1)
    monkeypatch.setattr(processors, "enable_card_libraries", lambda _folder: False)
    processor = choose_processor("auto", Path())
    assert not processor.is_card
    assert "were not found" in processor.reason


def test_when_the_card_fails_the_processor_takes_over(monkeypatch, tmp_path):
    class FakeRecogniser:
        def __init__(self, _model, processor):
            if processor.is_card:
                raise RuntimeError("out of memory")

        def transcribe(self, _samples, _pieces, _language):
            return Transcript([HeardWord("hello", 0.0, 0.5)], "en")

    add_model(tmp_path, "faster-whisper-tiny")
    model = choose_model(SpeechSettings(), tmp_path)
    monkeypatch.setattr(transcriber, "choose_model", lambda _settings, _folder: model)
    monkeypatch.setattr(
        transcriber,
        "choose_processor",
        lambda _device, _folder: Processor("cuda", "int8_float16", "Card."),
    )
    monkeypatch.setattr(transcriber, "Recogniser", FakeRecogniser)
    messages = []
    transcript = transcriber.transcribe(
        recording((1, 0.5)), SpeechSettings(), AiFolder(tmp_path), messages.append
    )
    assert [word.text for word in transcript.words] == ["hello"]
    assert "out of memory" in messages[1]


# Doctor


def test_doctor_reports_a_missing_model(monkeypatch):
    def nothing_found(_settings, _folder):
        raise StageError("No speech model", "Get one")

    monkeypatch.setattr(speech, "choose_model", nothing_found)
    result = speech.check_speech_model(SpeechSettings(), AiFolder(Path()))
    assert (result.status, result.fix) == (Status.MISSING, "Get one")


def test_doctor_says_why_the_card_is_not_used():
    result = speech.check_speech_acceleration(SpeechSettings(device="processor"), AiFolder(Path()))
    assert result.status is Status.NOT_FULLY_READY
    assert "settings" in result.detail


# The stage without a script


def test_the_transcript_has_one_sentence_per_line():
    words = [TimedWord(text, 0, 1, "", True) for text in ["Is", "it", "3.5?", "Yes.", "Good"]]
    assert transcript_text(words) == "Is it 3.5?\nYes.\nGood\n"


class HearsWords(TimingAnalyzer):
    def __init__(self, *words):
        self.words = [HeardWord(word, i, i + 0.5) for i, word in enumerate(words)]

    def transcribe(self, _context, _samples):
        return Transcript(self.words, "en")


@pytest.fixture
def stage_context(tmp_path, monkeypatch):
    monkeypatch.setattr(timing_analyzer, "find_tool", lambda _context, name: name)
    monkeypatch.setattr(timing_analyzer, "read_samples", lambda *_paths: recording((3, 0.5)))
    monkeypatch.setattr(
        timing_analyzer,
        "find_mouth_cues",
        lambda _rhubarb, _samples, words, _language: [
            {"start": 0.0, "end": 3.0, "value": "B", "dialog": " ".join(w.word for w in words)}
        ],
    )
    return StageContext(tmp_path, PROJECT_ROOT, {}, {}, log=lambda _message: None)


def test_without_a_script_the_heard_words_are_used(stage_context):
    HearsWords("Hello", "there.").run(stage_context)
    folder = stage_context.video_dir
    words = json.loads((folder / "words.json").read_text(encoding="utf-8"))
    assert words == [
        {"word": "Hello", "start": 0, "end": 0.5, "tag": "", "camera": "", "certainty": 1.0},
        {"word": "there.", "start": 1, "end": 1.5, "tag": "", "camera": "", "certainty": 1.0},
    ]
    assert (folder / "transcript.txt").read_text(encoding="utf-8") == "Hello there.\n"
    cues = json.loads((folder / "mouth_cues.json").read_text(encoding="utf-8"))
    assert cues["mouthCues"][0]["dialog"] == "Hello there."


def test_joined_words_are_as_certain_as_their_weakest_part():
    joined = join_fragments([HeardWord(" $3", 0, 1, 0.9), HeardWord(".5", 1, 2, 0.3)])
    assert joined == [HeardWord(" $3.5", 0, 2, 0.3)]


def test_unsure_words_are_found_in_the_text_each_in_its_own_place(stage_context):
    folder = stage_context.video_dir
    recording = folder / "recording.wav"
    recording.write_bytes(b"RIFF")
    stage = HearsWords()
    stage.words = [
        HeardWord(text, i, i + 0.5, certainty)
        for i, (text, certainty) in enumerate(
            [("the", 0.9), ("bosses.", 0.4), ("Beat", 0.9), ("the", 0.2), ("boss", 0.9)]
        )
    ]
    stage.run(stage_context)
    heard = read_heard_text(folder, recording)
    assert heard.text == "the bosses.\nBeat the boss\n"
    assert heard.unsure == [UnsureWord("bosses", 4), UnsureWord("the", 17)]


def test_words_heard_before_certainty_was_kept_point_nothing_out(tmp_path):
    recording = tmp_path / "recording.wav"
    recording.write_bytes(b"RIFF")
    assert read_heard_text(tmp_path, recording) is None
    (tmp_path / "transcript.txt").write_text("Hello\n", encoding="utf-8")
    (tmp_path / "words.json").write_text('[{"word": "Hello"}]', encoding="utf-8")
    assert read_heard_text(tmp_path, recording) == HeardText("Hello\n", [])


def test_a_replaced_recording_has_no_heard_words_yet(tmp_path):
    recording, transcript = tmp_path / "recording.wav", tmp_path / "transcript.txt"
    transcript.write_text("Hello", encoding="utf-8")
    recording.write_bytes(b"RIFF")
    os.utime(transcript, (1, 1))
    assert read_heard_text(tmp_path, recording) is None


def test_a_corrected_transcript_may_differ_more_than_a_script(stage_context):
    script = stage_context.video_dir / "script.txt"
    script.write_text("Praise Yharnam tonight friend", encoding="utf-8")
    stage = HearsWords("Praise", "your", "tonight", "friend")
    with pytest.raises(StageError, match="not found in the recording"):
        stage.run(stage_context)
    script.unlink()
    stage.run(stage_context)
    script.write_text("Praise Yharnam tonight friend", encoding="utf-8")
    stage.run(stage_context)
    words = json.loads((stage_context.video_dir / "words.json").read_text(encoding="utf-8"))
    assert [word["word"] for word in words] == ["Praise", "Yharnam", "tonight", "friend"]
    assert 0.5 <= words[1]["start"] < words[1]["end"] <= 2.0


def test_a_recording_without_speech_is_reported(stage_context):
    with pytest.raises(StageError, match="No speech"):
        HearsWords().run(stage_context)
