import pytest

from characteranimator.script import ScriptError, dialog_text, parse_script

POSES = ["base", "smug", "angry"]


def test_tags_apply_until_the_next_tag():
    words = parse_script("[smug] one two [angry] three\nfour", POSES)
    assert [(w.text, w.tag) for w in words] == [
        ("one", "smug"),
        ("two", "smug"),
        ("three", "angry"),
        ("four", "angry"),
    ]


def test_text_before_the_first_tag_is_base():
    words = parse_script("hello there [smug] you", POSES)
    assert [(w.text, w.tag) for w in words] == [
        ("hello", "base"),
        ("there", "base"),
        ("you", "smug"),
    ]


def test_line_numbers_are_kept():
    words = parse_script("one\n\n[smug] two", POSES)
    assert [w.line for w in words] == [1, 3]


def test_unknown_pose_names_the_line_and_lists_valid_ones():
    with pytest.raises(ScriptError) as error:
        parse_script("fine\n[smirky] oops", POSES)
    message = str(error.value)
    assert "Line 2" in message
    assert "smirky" in message
    assert "base, smug, angry" in message


def test_tag_with_spaces_inside_brackets_is_trimmed():
    assert parse_script("[ smug ] hi", POSES)[0].tag == "smug"


def test_two_tags_in_a_row_use_the_last():
    assert parse_script("[smug] [angry] hi", POSES)[0].tag == "angry"


def test_script_with_no_words_is_an_error():
    with pytest.raises(ScriptError, match="no words"):
        parse_script("[smug]\n", POSES)


def test_dialog_text_drops_tags_and_keeps_punctuation():
    words = parse_script("[smug] but honestly? Brilliant.", POSES)
    assert dialog_text(words) == "but honestly? Brilliant."


def test_without_a_pose_list_any_tag_is_accepted():
    assert parse_script("[whatever] hi")[0].tag == "whatever"
