"""The app's own voice engine. The real one, with its models, is never started here."""

import base64
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest

from characteranimator.ai_folder import AiFolder, ai_folder
from characteranimator.doctor.status import Status
from characteranimator.doctor.voice_engine import check_voice_engine
from characteranimator.voices import own_engine, speaking_process
from characteranimator.voices.engine import VoiceError, VoiceProgramNotRunning, VoiceRequest
from characteranimator.voices.own_engine import OwnEngine
from characteranimator.voices.speaking_models import speaking_models
from characteranimator.voices.speaking_process import SpeakingProcess
from characteranimator.voices.spoken_text import spoken_text
from fake_ai_folder import install_engine, install_model

REQUEST = VoiceRequest("omnivoice", sample=Path("me.wav"), sample_text="Hi")
SAMPLES = base64.b64encode(np.float32([0.5, -0.5]).tobytes()).decode()
SOUND = {"sounds": [SAMPLES], "sample_rate": 9}


class FakeProcess:
    log_file = "engine.log"

    def __init__(self, folder, model):
        self.started_with = (folder, model)
        self.requests = []
        self.answers = [{"ready": "graphics card"}]
        self.next_answer = SOUND
        self.ended = self.stopped = False

    def send(self, request):
        self.requests.append(request)
        self.answers.append(self.next_answer)

    def answer(self, check_stop, _longest):
        check_stop()
        return self.answers.pop(0)

    def has_ended(self):
        return self.ended

    def stop(self):
        self.stopped = True


@pytest.fixture
def folder(tmp_path):
    return install_engine(tmp_path / "ai")


@pytest.fixture
def started():
    return []


@pytest.fixture
def engine(started):
    def start(folder, model):
        started.append(FakeProcess(folder, model))
        return started[-1]

    return OwnEngine(start)


def speak(engine, folder, text="Hello", **how):
    with engine.awake(folder, lambda _: None, **how):
        return engine.speak(text, REQUEST)


def test_the_folder_comes_from_the_settings(tmp_path):
    assert ai_folder({}, tmp_path).path == tmp_path / "AI Models"
    assert ai_folder({"ai_folder": "../x"}, tmp_path / "app").path == tmp_path / "x"
    assert ai_folder({"ai_folder": str(tmp_path / "y")}, Path("app")).path == tmp_path / "y"


def test_the_engine_starts_only_to_speak_and_stops_afterwards(engine, folder, started):
    install_model(folder)
    said = []
    with engine.awake(folder, said.append):
        assert [model.id for model in engine.list_models() if model.available] == ["omnivoice"]
        assert (engine.list_voices(), started) == ([], [])
        speech = engine.speak("It costs 5 euros.", REQUEST)
        engine.speak("Bye.", REQUEST)
        assert not started[0].stopped
    assert (speech.samples.tolist(), speech.sample_rate) == ([0.5, -0.5], 9)
    assert (len(started), started[0].stopped) == (1, True)
    assert started[0].requests[0]["texts"] == ["It costs five euros."]
    assert started[0].requests[0]["sample_text"] == "Hi"
    assert "starting" in said[0]
    assert "graphics card" in said[1]


def test_lines_that_were_not_made_yet_are_asked_for_again(engine, folder, started):
    with engine.awake(folder, lambda _: None):
        engine.speak("Hello", REQUEST)
        started[0].next_answer = SOUND | {"sounds": [SAMPLES] * 2}
        sounds = engine.speak_lines(["One.", "Two.", "Three.", "Four."], REQUEST)
        assert len(list(sounds)) == 4
    asked = [request["texts"] for request in started[0].requests[1:]]
    assert asked == [["One.", "Two.", "Three.", "Four."], ["Three.", "Four."]]


def test_without_an_engine_the_user_is_told_where_to_choose_it(engine, tmp_path):
    with (
        pytest.raises(VoiceProgramNotRunning, match="no voice engine") as error,
        engine.awake(AiFolder(tmp_path), print),
    ):
        pass
    assert "Settings" in error.value.fix


def test_an_engine_may_stay_for_the_next_use(engine, folder, started, monkeypatch):
    timers = []

    class FakeTimer:
        def __init__(self, seconds, work):
            self.seconds, self.work, self.cancelled = seconds, work, False
            timers.append(self)

        def start(self):
            pass

        def cancel(self):
            self.cancelled = True

    monkeypatch.setattr(own_engine, "Timer", FakeTimer)
    speak(engine, folder, linger=60)
    speak(engine, folder, linger=60)
    assert (len(started), started[0].stopped) == (1, False)
    assert [timer.cancelled for timer in timers] == [True, False]
    timers[1].work()
    assert started[0].stopped


def test_another_folder_or_a_crash_means_a_new_engine(engine, folder, started, tmp_path):
    speak(engine, folder, linger=60)
    started[0].ended = True
    speak(engine, folder, linger=60)
    speak(engine, install_engine(tmp_path / "other"), linger=60)
    assert [process.stopped for process in started] == [True, True, False]
    engine._stop_later.cancel()


def test_a_folder_in_use_is_not_changed(engine, folder, tmp_path):
    with (
        engine.awake(folder, print),
        pytest.raises(VoiceError, match="busy"),
        engine.awake(install_engine(tmp_path / "other"), print),
    ):
        pass


def test_a_problem_is_told_and_the_engine_can_go_on(engine, folder, started):
    with engine.awake(folder, lambda _: None):
        engine.speak("Hello", REQUEST)
        started[0].next_answer = {"error": "out of memory"}
        with pytest.raises(VoiceError, match="out of memory") as memory:
            engine.speak("Hello", REQUEST)
        started[0].next_answer = {"error": "a file is damaged"}
        with pytest.raises(VoiceError, match="damaged") as damaged:
            engine.speak("Hello", REQUEST)
        assert ("graphics card" in memory.value.fix, "engine.log" in damaged.value.fix) == (1, 1)
        started[0].next_answer = SOUND
        engine.speak("Hello", REQUEST)
    assert len(started) == 1


def test_stopping_while_it_works_ends_the_engine(engine, folder, started):
    class Stopped(Exception):
        pass

    def stop():
        raise Stopped

    with engine.awake(folder, lambda _: None, check_stop=stop):
        with pytest.raises(Stopped):
            engine.speak("Hello", REQUEST)
        assert started[0].stopped


def test_someone_who_waits_for_a_turn_can_stop_or_look_at_the_models(engine, folder):
    def stop():
        raise InterruptedError

    with engine.awake(folder, print), engine._my_turn(), ThreadPoolExecutor() as others:
        with pytest.raises(InterruptedError):
            others.submit(speak, engine, folder, check_stop=stop).result(timeout=10)

        def look():
            with engine.awake(folder, print):
                return engine.list_models()

        assert others.submit(look).result(timeout=10)


# --- the program itself, with a stand-in that needs no model ----------------------------------

STAND_IN = """
import json, os, sys
print(json.dumps({"ready": sys.argv[1], "offline": os.environ["HF_HUB_OFFLINE"]}), flush=True)
for line in sys.stdin:
    if json.loads(line)["text"] == "crash":
        sys.exit(3)
    print(line, end="", flush=True)
"""


@pytest.fixture
def process(tmp_path, monkeypatch):
    worker = tmp_path / "worker.py"
    worker.write_text(STAND_IN)
    monkeypatch.setattr(speaking_process, "WORKER", worker)
    monkeypatch.setattr("characteranimator.core.temporary.gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(AiFolder, "python", Path(sys.executable))
    process = SpeakingProcess(AiFolder(tmp_path), "omnivoice")
    yield process
    process.stop()


def test_requests_are_answered_until_it_is_stopped(process, tmp_path):
    ready = process.answer(lambda: None, 30)
    assert ready == {"ready": str(tmp_path / "omnivoice"), "offline": "1"}
    process.send({"text": "Grüße"})
    assert process.answer(lambda: None, 30) == {"text": "Grüße"}
    process.stop()
    assert process.has_ended()


def test_an_engine_that_crashes_says_where_to_look(process):
    process.answer(lambda: None, 30)
    process.send({"text": "crash"})
    with pytest.raises(VoiceError, match="stopped by itself") as error:
        process.answer(lambda: None, 30)
    assert "voice-engine.log" in error.value.fix


def test_waiting_ends_when_asked_or_after_too_long(process):
    process.answer(lambda: None, 30)
    with pytest.raises(VoiceError, match="too long"):
        process.answer(lambda: None, 0)
    with pytest.raises(ZeroDivisionError):
        process.answer(lambda: 1 / 0, 30)


# --- the health check -------------------------------------------------------------------------


def test_the_health_check_names_what_is_missing(tmp_path):
    assert check_voice_engine(AiFolder(tmp_path / "no")).status is Status.MISSING
    folder = install_engine(tmp_path / "ai")
    result = check_voice_engine(folder)
    assert result.status is Status.NOT_FULLY_READY
    assert "config.json is not in" in result.steps[1].note
    install_model(folder)
    assert check_voice_engine(folder).status is Status.READY


def test_the_first_complete_model_is_used_when_none_is_chosen(tmp_path):
    def defaults():
        return [model.id for model in speaking_models(folder) if model.is_default]

    folder = install_engine(tmp_path / "ai")
    assert defaults() == []
    install_model(folder, "omnivoice")
    assert defaults() == ["omnivoice"]
    install_model(folder, "qwen3-tts-1.7b")
    assert defaults() == ["qwen3-tts-1.7b"]


def test_a_model_without_its_helper_packages_is_not_ready(tmp_path):
    folder = install_engine(tmp_path / "ai")
    install_model(folder, "qwen3-tts-1.7b")
    (folder.model("qwen3-tts-1.7b") / "helper/qwen_tts/__init__.py").unlink()
    qwen = speaking_models(folder)[0]
    assert not qwen.available
    assert "helper/qwen_tts" in qwen.note


# --- words as they are said -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("written", "said"),
    [
        (
            "Dr. Smith paid $250 million.",
            "Doctor Smith paid two hundred and fifty million dollars.",
        ),
        ("Pens, paper, etc.", "Pens, paper, et cetera."),
        ("Pens, etc., are here.", "Pens, et cetera, are here."),
        ("It costs $1.50, not $1.", "It costs one dollar and fifty cents, not one dollar."),
        ("It costs $1.25 million.", "It costs one point two five million dollars."),
        ("It costs £0.99.", "It costs ninety nine pence."),
        (
            "From 25-50% in 1,200 days.",
            "From twenty five to fifty per cent in one thousand two hundred days.",
        ),
        ("A 5th of $20m.", "A fifth of twenty million dollars."),
        ("No numbers here!", "No numbers here!"),
    ],
)
def test_numbers_and_short_forms_are_written_out(written, said):
    assert spoken_text(written, "English") == said


@pytest.mark.parametrize(
    "text", ["GPT-4", "3:00", "10:05", "100m", "5B", "1,2", "555-1234", "007", "1/2", "2026-12-24"]
)
def test_what_may_not_be_a_plain_number_is_left_to_the_model(text):
    assert spoken_text(f"Say {text} now.", "English") == f"Say {text} now."


def test_other_languages_are_left_alone():
    assert spoken_text("Das kostet 5 Euro.", "German") == "Das kostet 5 Euro."
