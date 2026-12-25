import numpy as np
import pytest

from characteranimator.performance.sections import section_starts
from characteranimator.performance.speech import Word, read_speech
from spoken import FPS, RATE, speech_of, spoken_words, voice


def texts(speech):
    return [" ".join(word.text for word in phrase.words) for phrase in speech.phrases]


def test_phrases_end_with_sentences_and_long_pauses():
    assert texts(speech_of("One two. Three four\nfive six")) == [
        "One two.",
        "Three four",
        "five six",
    ]


def test_a_comma_alone_does_not_end_a_phrase():
    assert texts(speech_of("One, two, three.")) == ["One, two, three."]


def test_abbreviations_do_not_end_a_phrase():
    assert texts(speech_of("Ask Dr. Smith today.")) == ["Ask Dr. Smith today."]


def test_a_new_tag_starts_a_phrase():
    speech = speech_of("one two [smug] three four")
    assert texts(speech) == ["one two", "three four"]
    assert speech.phrases[1].words[0].tag == "smug"


def test_words_are_shifted_by_the_lead_time():
    words = spoken_words("hello there")
    speech = read_speech(words, voice(words), RATE, FPS, lead_s=1.5)
    assert speech.phrases[0].start == pytest.approx(1.5)
    assert speech.duration == pytest.approx(len(voice(words)) / RATE + 1.5, abs=1e-6)
    assert len(speech.loudness) == round(speech.duration * FPS)


def test_a_loud_phrase_has_more_energy_than_a_quiet_one():
    words = spoken_words("same words here.\nsame words here.\nsame words here.")
    samples = np.random.default_rng(0).uniform(-0.2, 0.2, len(voice(words)))
    last = int(words[6].start * RATE)
    samples[last:] *= 4
    usual, _, loud = read_speech(words, samples, RATE, FPS).phrases
    assert loud.energy > 1.2 > usual.energy


def test_a_recording_without_words_gives_no_phrases():
    speech = read_speech([], np.zeros(RATE, "f4"), RATE, FPS)
    assert speech.phrases == ()
    assert speech.words == ()


def test_word_at_finds_the_nearest_word():
    speech = speech_of("alpha beta gamma")
    beta = speech.words[1]
    assert speech.phrases[0].word_at(beta.start + 0.05) == beta


def test_a_pause_is_only_long_compared_with_the_speakers_usual_ones():
    slow = section_starts(["a"] * 6, [0, 0.9, 0.9, 0.9, 1.0, 2.0])
    assert slow == [True, False, False, False, False, True]


def test_a_new_subject_opens_a_section_after_an_ordinary_pause():
    names = ["We begin", "It goes on", "So how is this relevant", "it goes on"]
    assert section_starts(names, [0, 0.5, 0.5, 0.5]) == [True, False, True, False]


def test_a_new_subject_without_a_pause_opens_nothing():
    starts = section_starts(["a", "b", "c", "first of all"], [0, 0.5, 0.5, 0.05])
    assert starts == [True, False, False, False]


def test_loudness_during_a_word_at_the_very_end_is_zero_not_an_error():
    speech = speech_of("hello")
    assert speech.loudness_during(Word("late", 1e3, 1e3 + 1)) == 0.0
