import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.shared_script import (
    cue_tags,
    cut_text,
    have_cues,
    is_cue,
    read_lines,
    refuse_problems,
    rename_speaker,
    script_of,
)
from characteranimator.app.turns import Bond

SPEAKERS = {"ada": "Ada", "ben": "Old Ben", "ben-2": "Old Ben 2"}


def problems(text):
    return [(line.number, line.problem) for line in read_lines(text, SPEAKERS) if line.problem]


def test_each_line_goes_to_the_layer_with_its_name():
    text = "Ada: [happy] Hello.\n\nold  ben: Hi: you.\nOLD BEN 2 : Hey.\nAda: Bye."
    lines = read_lines(text, SPEAKERS)
    assert [(line.number, line.layer, line.text) for line in lines] == [
        (1, "ada", "[happy] Hello."),
        (3, "ben", "Hi: you."),
        (4, "ben-2", "Hey."),
        (5, "ada", "Bye."),
    ]
    assert not have_cues(lines)
    assert script_of(lines, "ada") == "[happy] Hello.\n\nBye."


def test_a_line_without_a_name_goes_on_with_the_one_above():
    lines = read_lines("Ada: Hello,\nmy dear friend.", SPEAKERS)
    assert [line.text for line in lines] == ["Hello, my dear friend."]


def test_a_tag_before_the_name_belongs_to_the_line():
    assert read_lines("[happy] Ada: Hello.", SPEAKERS)[0].text == "[happy] Hello."


def test_cues_are_read_and_taken_out():
    text = (
        "Old Ben: I had to\n"
        "Ada: [cuts old ben off] [shrug] Wait.\n"
        "Old Ben: [wait 1,5 s] No.\n"
        "Ada: [together with Old Ben 2] Yes!\n"
        "Old Ben 2: [Waits for Ada] [wait for 2 seconds] Good."
    )
    lines = read_lines(text, SPEAKERS)
    assert [(line.turn.bond, line.turn.partner, line.turn.pause) for line in lines] == [
        (Bond.NONE, "", None),
        (Bond.CUTS_OFF, "ben", None),
        (Bond.NONE, "", 1.5),
        (Bond.TOGETHER, "ben-2", None),
        (Bond.WAITS_FOR, "ada", 2.0),
    ]
    assert [line.text for line in lines][1:3] == ["[shrug] Wait.", "No."]


def test_a_cue_inside_a_line_starts_a_new_part():
    lines = read_lines("Ada: [happy] Look [wait 1 s] [wave] there.", SPEAKERS)
    assert [(line.number, line.text, line.turn.pause) for line in lines] == [
        (1, "[happy] Look", None),
        (1, "[wave] there.", 1.0),
    ]


@pytest.mark.parametrize(
    ("text", "number", "words"),
    [
        ("Ada: Hi.\nRobin: Hello.", 2, "no layer called 'Robin'"),
        ("Hello there.", 1, "no name"),
        ("Ada: [cuts Robin off] Hi.", 1, "no layer called 'Robin'"),
        ("Ada: [waits for Ada] Hi.", 1, "somebody else"),
        ("Ada: [wait a moment] Hi.", 1, "not clear"),
        ("Ada: [wait 100 s] Hi.", 1, "too long"),
        ("Ada: [wave]", 1, "no words"),
        ("Ada: Hi. [wait 1 s]", 1, "no words"),
        ("Old Ben: Hi.\nAda: [cuts Old Ben off] [wait 1 s] No.", 2, "Keep one"),
        ("Ada: [waits for Old Ben] Hi.", 1, "Old Ben says nothing"),
        ("Ada: [cuts Old Ben off] Hi.\nOld Ben: No.", 1, "not said anything"),
        ("Old Ben: A.\nOld Ben 2: B.\nAda: [cuts Old Ben off] C.", 3, "already finished"),
    ],
)
def test_what_is_wrong_is_said_with_its_line(text, number, words):
    found = problems(text)
    assert len(found) == 1
    assert found[0][0] == number
    assert words in found[0][1]


def test_lines_that_wait_for_each_other_are_named():
    found = problems("Ada: [waits for Old Ben] A.\nOld Ben: [waits for Ada] B.")
    assert [number for number, _ in found] == [1, 2]
    assert "lines 1 and 2 wait for each other" in found[0][1]


def test_a_script_with_a_problem_is_refused():
    with pytest.raises(AppError, match="Line 2: There is no layer"):
        refuse_problems(read_lines("Ada: Hi.\nRobin: Hello.", SPEAKERS))
    refuse_problems(read_lines("Ada: Hi.", SPEAKERS))


def test_offered_cues_are_cues():
    assert all(is_cue(tag.text.strip("[]")) for tag in cue_tags("Old Ben"))
    assert not is_cue("happy")
    assert not is_cue("camera left")


def test_a_new_name_goes_before_the_lines_and_into_the_cues():
    text = (
        "Ben: Hi Ben: you.\n[sad] ben: No.\nBen 2: [cuts Ben off] A.\nAda: [together with Ben] B."
    )
    assert rename_speaker(text, "Ben", "Kim") == (
        "Kim: Hi Ben: you.\n[sad] Kim: No.\nBen 2: [cuts Kim off] A.\nAda: [together with Kim] B."
    )


def test_words_after_a_cut_are_left_out():
    text = "[angry] The bus broke [shrug] down now"
    assert cut_text(text, 0.5) == "[angry] The bus"
    assert cut_text(text, 1.0) == text
    assert cut_text(text, 0.0) == "[angry] The"
