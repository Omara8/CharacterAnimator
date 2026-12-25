import pytest

from characteranimator.performance.mood_faces import MOOD_FACES
from characteranimator.performance.moods import MOODS, TAG_MOODS, moods_of
from characteranimator.performance.tags import MOOD_GROUPS, UnknownTag, unknown_tags, usable_tags
from spoken import speech_of


def moods(script):
    return moods_of(speech_of(script).phrases)


@pytest.mark.parametrize(
    ("text", "mood"),
    [
        ("That was a disaster.", "angry"),
        ("Unfortunately it ended.", "sad"),
        ("I love it.", "happy"),
        ("But honestly it was simple.", "smug"),
        ("Suddenly it was gone.", "surprised"),
        ("How is this relevant?", "surprised"),
        ("The film came out in May.", "calm"),
        ("It is not great.", "calm"),
        ("He felt terrible.", "sad"),
    ],
)
def test_a_mood_is_guessed_from_the_words(text, mood):
    assert moods(text) == [mood]


def test_a_tag_decides_the_mood_until_the_next_tag():
    assert moods("[smug] I love it. I hate it. [neutral] I love it.") == ["smug", "smug", "calm"]


def test_a_move_tag_keeps_the_tagged_mood_before_it():
    assert moods("[angry] Fine. [shrug] Who cares.") == ["angry", "angry"]


def test_base_and_unknown_tags_leave_the_mood_to_the_words():
    assert moods("[base] I love it. [wobbly] I love it.") == ["happy", "happy"]


def test_every_mood_has_a_face():
    assert set(TAG_MOODS.values()) == set(MOODS) == set(MOOD_FACES)


def test_every_mood_tag_is_listed_once_under_a_heading():
    listed = [tag for tag in usable_tags() if tag.kind == "mood"]
    assert sorted(tag.name for tag in listed) == sorted({"base", *TAG_MOODS})
    assert {tag.group for tag in listed} == set(MOOD_GROUPS)
    assert all(len(tag.description) < 60 for tag in listed)


def test_usable_tags_cover_moods_moves_and_poses_once_each():
    tags = usable_tags(poses=["base", "smug", "heroic"])
    names = [tag.name for tag in tags]
    assert {"smug", "excited", "shrug", "heroic", "base"} <= set(names)
    assert len(names) == len(set(names))
    assert all(tag.description and "\n" not in tag.description for tag in tags)


def test_unknown_tags_are_reported_with_their_line():
    script = "[smug] hello [Shrug] there\n[wobbly] oops [heroic] yes"
    assert unknown_tags(script, poses=["heroic"]) == [UnknownTag("wobbly", 2)]
    assert [tag.name for tag in unknown_tags(script)] == ["wobbly", "heroic"]
