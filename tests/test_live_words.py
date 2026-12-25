"""The live character understands what is said: when it listens, what it reads and how it acts."""

import threading
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from characteranimator.ai_folder import AiFolder
from characteranimator.config import SpeechSettings
from characteranimator.core.stage import StageError
from characteranimator.live.attention import LONGEST_S, PAUSE_S, Attention
from characteranimator.live.gestures import Gestures
from characteranimator.live.moves import MovePlayer
from characteranimator.live.pace import FPS
from characteranimator.live.reading import Reader
from characteranimator.live.words import LiveWords
from characteranimator.performance.meaning import Moment
from characteranimator.performance.moves import move_named
from characteranimator.performance.vocabulary import Meaning
from characteranimator.transcribing import quick_ear
from characteranimator.transcribing.quick_ear import QuickEar, at_model_rate

RATE = 16000
PICTURE = RATE // FPS
LOUD, QUIET = np.full(PICTURE, 0.3), np.zeros(PICTURE)


def hear(attention: Attention, seconds: float, sound: np.ndarray = LOUD) -> list:
    stretches = []
    for _ in range(round(seconds * FPS)):
        attention.take(RATE, sound)
        attention.notice(sound is LOUD)
        if stretch := attention.next_stretch():
            stretches.append(stretch)
    return stretches


def meanings(moments: tuple[Moment, ...]) -> list[Meaning]:
    return [moment.meaning for moment in moments]


# When it listens


def test_silence_is_never_read():
    assert hear(Attention(FPS), 5, QUIET) == []


def test_a_voice_that_was_there_before_the_first_sound_does_no_harm():
    attention = Attention(FPS)
    attention.notice(is_voice=True)
    assert attention.next_stretch() is None
    assert hear(attention, 1)


def test_a_growing_stretch_is_read_again_from_its_start():
    attention = Attention(FPS)
    hear(attention, 2, QUIET)
    lengths = [len(stretch.samples) / RATE for stretch in hear(attention, 1.6)]
    assert len(lengths) == 3
    assert lengths == sorted(lengths)
    assert 0.8 <= lengths[0] <= 1.2  # half a second of voice, and a little from before it


def test_after_a_pause_the_stretch_is_whole_and_the_next_starts_fresh():
    attention = Attention(FPS)
    hear(attention, 1)
    ending = hear(attention, 3, QUIET)
    assert [stretch.is_whole for stretch in ending][-1]
    assert len(ending) <= 2  # it is not read again and again in the silence
    assert len(ending[-1].samples) / RATE == pytest.approx(1 + PAUSE_S, abs=0.1)
    assert len(hear(attention, 0.6)[0].samples) / RATE < 1


def test_a_long_stretch_is_cut_at_its_quietest_place():
    attention = Attention(FPS)
    hear(attention, LONGEST_S - 0.7)
    for _ in range(6):
        attention.take(RATE, QUIET)
        attention.notice(is_voice=True)
    whole = [stretch for stretch in hear(attention, 1) if stretch.is_whole]
    assert len(whole) == 1
    assert len(whole[0].samples) / RATE == pytest.approx(LONGEST_S - 0.6, abs=0.1)


def test_another_rate_starts_over():
    attention = Attention(FPS)
    hear(attention, 1)
    for _ in range(2):
        attention.take(48000, np.full(24000, 0.3))
        attention.notice(is_voice=True)
    stretch = attention.next_stretch()
    assert (stretch.rate, len(stretch.samples)) == (48000, 48000)


# What it reads


def test_every_meaning_is_noticed_once_while_the_text_grows():
    reader = Reader()
    first = reader.read("I am not sure", 1, is_whole=False)
    again = reader.read("I am not sure about it, wait for", 2, is_whole=False)
    assert Meaning.UNSURE not in meanings(again) or Meaning.UNSURE not in meanings(first)
    assert reader.read("I am not sure about it, wait for", 3, is_whole=False) == ()


def test_the_last_word_counts_once_it_is_settled():
    reader = Reader()
    assert Meaning.NO not in meanings(reader.read("That is never", 1, is_whole=False))
    assert Meaning.NO in meanings(reader.read("That is never", 2, is_whole=True))


def test_a_question_counts_when_it_is_over():
    reader = Reader()
    assert Meaning.QUESTION not in meanings(reader.read("Did he go?", 1, is_whole=False))
    after = reader.read("Did he go? Then", 2, is_whole=False)
    assert meanings(after).count(Meaning.QUESTION) == 1


def test_a_word_on_both_sides_of_a_cut_counts_once_and_later_again():
    reader = Reader()
    assert Meaning.WAIT in meanings(reader.read("Please wait.", 1, is_whole=True))
    assert Meaning.WAIT not in meanings(reader.read("Wait.", 1.5, is_whole=True))
    assert Meaning.WAIT in meanings(reader.read("Wait.", 9, is_whole=True))


def test_a_number_with_a_point_stays_in_its_sentence():
    assert Reader().read("It costs 3.5 dollars.", 1, is_whole=True)


# How the reading goes on beside the pictures


class SlowEar:
    """Answers when it is told to."""

    def __init__(self, text: str = "No, no.", refusal: Exception | None = None):
        self.text, self.refusal = text, refusal
        self.go_on, self.asked = threading.Event(), 0

    def wake(self) -> None:
        if self.refusal:
            raise self.refusal

    def hear(self, _rate: int, _samples: np.ndarray) -> str:
        self.asked += 1
        self.go_on.wait(10)
        if not self.text:
            raise RuntimeError("out of memory")
        return self.text

    def sleep(self) -> None:
        pass


@pytest.fixture
def follow():
    made = []

    def make(ear: SlowEar) -> LiveWords:
        words = LiveWords(ear, FPS)
        made.append((words, ear))
        words.want(True)
        settle(words)
        return words

    yield make
    for words, ear in made:
        ear.go_on.set()
        words.close()


def settle(words: LiveWords) -> None:
    """Wait until its thread has done all it was given."""
    words._thread.submit(lambda: None).result(10)
    words.noticed(0)


def talk(words: LiveWords, pictures: int) -> list[tuple[Moment, ...]]:
    noticed = []
    for _ in range(pictures):
        words.take(RATE, LOUD)
        noticed.append(words.noticed(0.8))
    return noticed


def test_the_pictures_never_wait_for_the_reading(follow):
    ear = SlowEar()
    words = follow(ear)
    assert not any(talk(words, 60))
    ear.go_on.set()
    words._thread.submit(lambda: None).result(10)
    assert ear.asked == 1  # one at a time
    assert talk(words, 1)[0]


def test_nothing_from_before_a_break_is_noticed_after_it(follow):
    ear = SlowEar()
    words = follow(ear)
    talk(words, 30)
    words.want(False)
    words.want(True)
    ear.go_on.set()
    settle(words)
    assert words.noticed(0) == ()


def test_a_pc_that_cannot_do_it_says_why_and_the_show_goes_on(follow):
    words = follow(SlowEar(refusal=StageError("No speech model was found", "Get one")))
    assert words.problem == (
        "The moves do not follow your words: No speech model was found. Get one."
    )
    assert talk(words, 60)[-1] == ()


def test_a_failure_while_reading_is_told_until_it_is_wanted_anew(follow):
    ear = SlowEar(text="")
    words = follow(ear)
    ear.go_on.set()
    talk(words, 30)
    settle(words)
    assert "out of memory" in words.problem
    words.want(False)
    assert words.problem == ""


# How it acts


def moment(meaning: Meaning, weight: float = 0.8) -> Moment:
    return Moment(meaning, 0.0, weight, str(meaning), subject=str(meaning))


@pytest.fixture
def gestures():
    player = MovePlayer()
    started = []
    begin = player.start

    def start(name: str, *how, **more) -> None:
        started.append(name)
        begin(name, *how, **more)

    player.start = start
    return Gestures(player, np.random.default_rng(1)), started


def test_a_meaning_gets_a_move_that_fits(gestures):
    act, started = gestures
    act.act_out((moment(Meaning.BIG, 0.4), moment(Meaning.GREET, 0.9)), 0)
    assert len(started) == 1
    assert Meaning.GREET in move_named(started[0]).meanings


def test_a_move_only_gives_way_to_a_weightier_one(gestures):
    act, started = gestures
    act.beat(0.8, 1.0)
    act.act_out((moment(Meaning.NO, 0.6),), 1.1)
    act.act_out((moment(Meaning.BIG, 0.5),), 1.2)
    assert len(started) == 2
    act.act_out((moment(Meaning.BIG, 0.9),), 1.3)
    assert len(started) == 3


def test_what_was_asked_for_is_never_interrupted(gestures):
    act, started = gestures
    act.play("wave", 0)
    act.act_out((moment(Meaning.NO, 1.0),), 0.2)
    assert started == ["wave"]
    act.act_out((moment(Meaning.NO, 1.0),), 20)
    assert len(started) == 2


# The ear itself


@pytest.mark.parametrize("rate", [48000, 44100, 16000, 8000])
def test_any_rate_reaches_the_model_as_the_same_sound(rate):
    times = np.arange(rate) / rate
    heard = at_model_rate(rate, np.sin(2 * np.pi * 440 * times))
    same = np.sin(2 * np.pi * 440 * np.arange(RATE) / RATE)
    assert heard.dtype == np.float32
    np.testing.assert_allclose(heard, same, atol=0.01)


def test_the_ear_refuses_a_pc_without_a_card_that_can_do_it(monkeypatch):
    monkeypatch.setattr(quick_ear, "choose_model", lambda _settings, _folder: None)
    ear = QuickEar(lambda: SpeechSettings(device="processor"), lambda: AiFolder(Path()))
    with pytest.raises(StageError, match="too slow"):
        ear.wake()


def test_words_that_were_only_noise_are_left_out():
    class Model:
        def transcribe(self, _samples, **_how):
            said = SimpleNamespace(text=" Good evening.", no_speech_prob=0.1)
            noise = SimpleNamespace(text=" Thank you.", no_speech_prob=0.85)
            return [said, noise], None

    ear = QuickEar(SpeechSettings, lambda: AiFolder(Path()))
    ear._model = Model()
    assert ear.hear(RATE, LOUD) == "Good evening."
