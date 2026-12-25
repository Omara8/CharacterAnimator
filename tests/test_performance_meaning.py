import pytest

from characteranimator.performance.meaning import find_moments, plain
from characteranimator.performance.vocabulary import Meaning as M
from spoken import phrase_of


def meanings(text):
    return {moment.meaning for moment in find_moments(phrase_of(text))}


@pytest.mark.parametrize(
    ("word", "read"),
    [("$250", "250 dollars"), ("50%", "50 percent"), ("Don’t,", "don't"), ("312.5.", "312.5")],
)
def test_words_are_simplified_before_the_rules_read_them(word, read):
    assert plain(word) == read


@pytest.mark.parametrize(
    ("text", "low", "high"),
    [
        ("anywhere between twenty-five to fifty percent of it", "twenty-five", "fifty"),
        ("it lasts between ten and twelve hours", "ten", "twelve"),
        ("from $250 million to $300 million", "$250", "$300"),
        ("bake it for 30 to 40 minutes", "30", "40"),
    ],
)
def test_ranges_know_when_both_ends_are_said(text, low, high):
    phrase = phrase_of(text)
    (moment,) = [m for m in find_moments(phrase) if m.meaning is M.RANGE]
    starts = {word.text: word.start for word in phrase.words}
    assert (moment.time, moment.second) == (starts[low], starts[high])


@pytest.mark.parametrize("text", ["it is 70-80% done", "it is 70 -80% done"])
def test_a_range_written_with_a_dash_still_takes_time(text):
    (moment,) = [m for m in find_moments(phrase_of(text)) if m.meaning is M.RANGE]
    assert moment.second > moment.time


@pytest.mark.parametrize(
    ("text", "meaning"),
    [
        ("they take 50% of that", M.HALF),
        ("cut it in half", M.HALF),
        ("nine hundred thousand dollars", M.AMOUNT),
        ("that was a huge success", M.BIG),
        ("every single movie", M.ALL),
        ("add a pinch of salt", M.SMALL),
        ("number two, plan your day", M.SECOND),
        ("first, the screen", M.FIRST),
        ("pay back the people", M.GIVE),
        ("that leaves the studio with nothing left", M.TAKE),
        ("they earned it", M.TAKE),
        ("I have never been there", M.NO),
        ("it doesn't work", M.NO),
        ("exactly like that", M.YES),
        ("it tastes delicious", M.GOOD),
        ("wait for a sale", M.WAIT),
        ("I don't know", M.UNSURE),
        ("welcome back to the channel", M.GREET),
        ("listen to the crust", M.HEAR),
        ("look at this", M.LOOK),
        ("imagine a small town", M.THINK),
        ("the answer is clever", M.IDEA),
        ("the whole thing was a disaster", M.WRONG),
        ("this is ridiculous", M.STRONG),
        ("on the other hand, it is quick", M.CONTRAST),
        ("so it averages out", M.TOTAL),
        ("mix it together", M.TOGETHER),
        ("the prices increased", M.RISE),
        ("sales dropped", M.FALL),
        ("two years ago", M.BEHIND),
        ("and then he left", M.NEXT),
        ("suddenly it was dark", M.SUDDEN),
        ("he walked into a bar", M.GO),
        ("put it in a bowl", M.MAKE),
        ("to break this down", M.EXPLAIN),
        ("here's the strange part", M.PRESENT),
        ("why is that?", M.QUESTION),
    ],
)
def test_everyday_sentences_are_understood(text, meaning):
    assert meaning in meanings(text)


@pytest.mark.parametrize(
    ("text", "not_meant"),
    [
        ("to break this down", M.FALL),
        ("anyone who knows him", M.THINK),
        ("race, gender or sexuality", M.CONTRAST),
        ("now this is so", M.EXPLAIN),
        ("it looks like rain", M.LOOK),
        ("that isn't a mistake", M.WRONG),
        ("it just isn't great", M.GOOD),
        ("not only that", M.SMALL),
        ("no doubt about it", M.NO),
        ("it takes five minutes", M.TAKE),
        ("he is my best friend", M.GOOD),
        ("we met in the fall", M.FALL),
        ("it was there for the first time", M.FIRST),
    ],
)
def test_words_that_only_look_meaningful_are_left_alone(text, not_meant):
    assert not_meant not in meanings(text)


def test_a_comma_ends_the_reach_of_a_not():
    assert M.GOOD in meanings("no, great idea")


def test_words_are_claimed_by_one_meaning_only():
    moments = find_moments(phrase_of("they take fifty percent"))
    at_fifty = [moment for moment in moments if moment.word == "fifty"]
    assert [moment.meaning for moment in at_fifty] == [M.HALF]


def test_another_language_gives_no_moments():
    assert find_moments(phrase_of("Das Wetter ist heute schön")) == []
