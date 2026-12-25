"""Pretend recordings: a script spoken by a made-up voice, so the acting can be tested."""

import numpy as np

from characteranimator.performance.speech import Phrase, Speech, Word, read_speech
from characteranimator.script import parse_script

RATE, FPS = 8000, 30
SECONDS_PER_LETTER = 0.065
PAUSES = {",": 0.2, ".": 0.4, "?": 0.4, "!": 0.4}
LINE_PAUSE = 0.6
LEAD_S = 2.0


def spoken_words(script: str) -> list[Word]:
    """Words at an even pace, with a pause after punctuation and a longer one after a line."""
    words, time, line = [], 0.0, 1
    for said in parse_script(script):
        if said.line != line:
            time, line = time + LINE_PAUSE, said.line
        end = time + 0.08 + SECONDS_PER_LETTER * len(said.text)
        words.append(Word(said.text, round(time, 3), round(end, 3), said.tag, said.camera))
        time = end + 0.05 + PAUSES.get(said.text[-1], 0.0)
    return words


def voice(words: list[Word]) -> np.ndarray:
    """Noise while a word is said, louder for some words than for others."""
    samples = np.zeros(int((words[-1].end + 0.3) * RATE), "f4")
    random = np.random.default_rng(1)
    for word in words:
        first, last = int(word.start * RATE), int(word.end * RATE)
        samples[first:last] = random.uniform(0.3, 1.0) * random.uniform(-1, 1, last - first)
    return samples


def speech_of(script: str) -> Speech:
    words = spoken_words(script)
    return read_speech(words, voice(words), RATE, FPS, LEAD_S)


def phrase_of(text: str) -> Phrase:
    """One phrase on its own, however it is punctuated inside."""
    return Phrase(tuple(spoken_words(text)), 1.0, opens_section=False)
