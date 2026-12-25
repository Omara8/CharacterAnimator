import pytest

from characteranimator.script import ScriptWord
from characteranimator.transcribing.spoken_forms import normalize
from characteranimator.transcribing.timing import (
    AlignmentError,
    HeardWord,
    align_words,
    keep_heard_words,
)


def script(text, tag="base"):
    return [ScriptWord(piece, tag, 1) for piece in text.split()]


def heard(*items):
    return [HeardWord(text, start, end) for text, start, end in items]


def test_normalize_drops_punctuation_and_case():
    assert normalize("Brilliant,") == "brilliant"
    assert normalize("don't") == "dont"
    assert normalize("—") == ""


def test_matching_words_take_the_heard_times():
    timed = align_words(
        script("hello there friend"),
        heard((" Hello", 0.1, 0.4), (" there,", 0.5, 0.8), (" friend.", 0.9, 1.3)),
        2.0,
    )
    assert [(w.word, w.start, w.end, w.aligned) for w in timed] == [
        ("hello", 0.1, 0.4, True),
        ("there", 0.5, 0.8, True),
        ("friend", 0.9, 1.3, True),
    ]


def test_script_text_and_tags_are_kept():
    words = [ScriptWord("Hello,", "smug", 1), ScriptWord("there.", "angry", 1)]
    timed = align_words(words, heard(("hello", 0, 1), ("there", 1, 2)), 2.0)
    assert [(w.word, w.tag) for w in timed] == [("Hello,", "smug"), ("there.", "angry")]


def many_words(count=40):
    return [f"word{n}" for n in range(count)]


def test_a_missed_word_gets_a_time_between_its_neighbours():
    names = many_words()
    items = [(name, i * 0.5, i * 0.5 + 0.4) for i, name in enumerate(names) if i != 20]
    timed = align_words(script(" ".join(names)), heard(*items), 30.0)
    guessed = timed[20]
    assert not guessed.aligned
    assert timed[19].end <= guessed.start < guessed.end <= timed[21].start


def test_a_missed_word_at_the_start_is_spread_from_zero():
    names = many_words()
    items = [(name, 1 + i * 0.5, 1 + i * 0.5 + 0.4) for i, name in enumerate(names) if i != 0]
    timed = align_words(script(" ".join(names)), heard(*items), 30.0)
    assert timed[0].start == 0.0
    assert timed[0].end <= timed[1].start


def test_a_missed_word_at_the_end_is_spread_to_the_audio_end():
    names = many_words()
    items = [(name, i * 0.5, i * 0.5 + 0.4) for i, name in enumerate(names) if i != 39]
    timed = align_words(script(" ".join(names)), heard(*items), 30.0)
    assert timed[39].end == pytest.approx(30.0)


def test_times_never_go_backwards():
    names = many_words(80)
    items = [(name, i * 0.5, i * 0.5 + 0.4) for i, name in enumerate(names) if i not in (5, 6, 7)]
    timed = align_words(script(" ".join(names)), heard(*items), 30.0)
    starts = [w.start for w in timed]
    assert starts == sorted(starts)
    assert all(w.end >= w.start for w in timed)


def test_a_slightly_misheard_word_still_counts_as_matched():
    names = many_words()
    items = [(name, i * 0.5, i * 0.5 + 0.4) for i, name in enumerate(names)]
    items[10] = ("word1O", items[10][1], items[10][2])
    timed = align_words(script(" ".join(names)), heard(*items), 30.0)
    assert timed[10].aligned


def test_too_many_missing_words_stops_and_names_them():
    names = many_words(20)
    items = [(name, i * 0.5, i * 0.5 + 0.4) for i, name in enumerate(names) if i not in (3, 4)]
    with pytest.raises(AlignmentError) as error:
        align_words(script(" ".join(names)), heard(*items), 30.0)
    assert "word3, word4" in str(error.value)
    assert "2 of 20" in str(error.value)


def test_words_without_letters_are_left_out():
    timed = align_words(script("hello — there"), heard(("hello", 0, 1), ("there", 1, 2)), 2.0)
    assert [w.word for w in timed] == ["hello", "there"]


def test_extra_heard_words_are_ignored():
    timed = align_words(
        script("hello there"), heard(("uh", 0, 0.2), ("hello", 0.3, 0.6), ("there", 0.7, 1.0)), 2.0
    )
    assert [(w.word, w.start) for w in timed] == [("hello", 0.3), ("there", 0.7)]


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("$250 million", "two hundred and fifty million dollars"),
        ("$250 million", "250 million"),
        ("two hundred and fifty million dollars", "$250 million"),
        ("50%", "fifty percent"),
        ("50 per cent", "50%"),
        ("25-50%", "twenty-five to fifty percent"),
        ("in 1995", "in nineteen ninety-five"),
        ("the 21st", "the twenty-first"),
        ("$312.5", "three hundred and twelve point five dollars"),
        ("second hand", "secondhand"),
    ],
)
def test_numbers_match_however_they_are_written(written, said):
    items = [(word, i * 0.5, i * 0.5 + 0.4) for i, word in enumerate(said.split())]
    timed = align_words(script(written), heard(*items), 30.0)
    assert [w.word for w in timed if not w.aligned] == []
    assert timed[0].start == 0.0
    assert timed[-1].end == pytest.approx(items[-1][2])


def test_different_numbers_do_not_match():
    with pytest.raises(AlignmentError):
        align_words(script("$250 million"), heard(("$700", 0, 1), ("billion", 1, 2)), 2.0)


def test_heard_words_are_kept_without_a_script():
    timed = keep_heard_words(heard((" Hello,", 0.1, 0.4), (" -", 0.4, 0.5), (" you.", 0.5, 0.9)))
    assert [(w.word, w.tag, w.start) for w in timed] == [("Hello,", "", 0.1), ("you.", "", 0.5)]
