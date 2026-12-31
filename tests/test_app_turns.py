"""When each line of a conversation is heard. Nothing here needs a sound."""

import pytest

from characteranimator.app.turns import (
    CUT_IN_S,
    FADE_S,
    GAP_S,
    LEAD_S,
    LEAST_HEARD_S,
    TAIL_S,
    Bond,
    Fault,
    Turn,
    find_troubles,
    schedule,
    total_seconds,
)


def cuts(speaker, partner):
    return Turn(speaker, Bond.CUTS_OFF, partner)


def waits(speaker, partner, pause=None):
    return Turn(speaker, Bond.WAITS_FOR, partner, pause)


def together(speaker, partner, pause=None):
    return Turn(speaker, Bond.TOGETHER, partner, pause)


def starts(turns, lengths):
    return [slot.start for slot in schedule(turns, lengths)]


def faults(turns):
    return {index: trouble.fault for index, trouble in find_troubles(turns).items()}


def test_without_cues_one_speaks_after_the_other():
    slots = schedule([Turn("ada"), Turn("ben")], [2.0, 1.0])
    assert slots[0].start == LEAD_S
    assert slots[1].start == pytest.approx(slots[0].end + GAP_S)
    assert total_seconds(slots) == pytest.approx(LEAD_S + 2 + GAP_S + 1 + TAIL_S)


def test_a_whole_conversation():
    turns = [
        Turn("ada"),
        Turn("ben"),
        cuts("ada", "ben"),
        Turn("ben", pause=1.5),
        together("ada", "ben"),
        together("ben", "ada"),
    ]
    slots = schedule(turns, [2.0, 4.0, 1.5, 1.0, 1.0, 1.2])
    assert not find_troubles(turns)
    assert [slot.start for slot in slots] == pytest.approx([0.15, 2.45, 6.15, 9.15, 10.45, 10.45])
    assert slots[1].fades_from == pytest.approx(slots[2].start)
    assert slots[1].end == pytest.approx(slots[2].start + FADE_S)
    assert [slot.fades_from for slot in slots].count(None) == 5
    assert total_seconds(slots) == pytest.approx(11.65 + TAIL_S)


def test_the_same_lengths_always_give_the_same_times():
    turns = [Turn("ada"), together("ben", "ada"), cuts("cleo", "ada")]
    assert schedule(turns, [3.0, 1.0, 1.0]) == schedule(turns, [3.0, 1.0, 1.0])


def test_an_empty_conversation():
    assert schedule([], []) == []
    assert total_seconds([]) == TAIL_S


def test_a_pause_before_the_first_line():
    assert starts([Turn("ada", pause=2.0)], [1.0]) == [2.0]


# --- cutting off ------------------------------------------------------------------------------


def test_a_line_is_never_cut_off_before_it_has_started():
    first, second = schedule([Turn("ben"), cuts("ada", "ben")], [0.6, 1.0])
    assert second.start == pytest.approx(first.start + 0.3)
    assert first.start < first.fades_from < first.end


def test_a_line_of_one_moment_is_heard_to_its_end():
    first, second = schedule([Turn("ben"), cuts("ada", "ben")], [0.2, 1.0])
    assert first.fades_from is None
    assert first.start < second.start


def test_enough_of_a_short_line_is_heard():
    length = LEAST_HEARD_S + CUT_IN_S / 2
    first, second = schedule([Turn("ben"), cuts("ada", "ben")], [length, 1.0])
    assert second.start == pytest.approx(first.start + length / 2)


def test_two_can_cut_off_the_same_line():
    slots = schedule([Turn("ben"), cuts("ada", "ben"), cuts("cleo", "ben")], [3.0, 1.0, 1.0])
    assert slots[1].start == slots[2].start
    assert slots[0].end == pytest.approx(slots[1].start + FADE_S)


def test_the_one_who_cuts_in_can_be_cut_off_too():
    slots = schedule([Turn("ben"), cuts("ada", "ben"), cuts("ben", "ada")], [3.0, 2.0, 1.0])
    assert slots[0].fades_from is not None
    assert slots[1].fades_from == pytest.approx(slots[2].start)


def test_a_line_that_shares_its_time_can_still_be_cut_off():
    turns = [Turn("ben"), together("cleo", "ben"), cuts("ada", "ben")]
    assert not find_troubles(turns)
    assert schedule(turns, [3.0, 1.0, 1.0])[0].fades_from is not None


def test_nobody_can_be_cut_off_who_has_not_spoken():
    assert faults([cuts("ada", "ben"), Turn("ben")]) == {0: Fault.NOTHING_BEFORE}


def test_a_line_that_is_over_cannot_be_cut_off():
    assert faults([Turn("ben"), Turn("cleo"), cuts("ada", "ben")]) == {2: Fault.ALREADY_OVER}


# --- waiting and speaking together ------------------------------------------------------------


def test_waiting_for_one_does_not_wait_for_the_others():
    turns = [Turn("ada"), together("ben", "ada"), waits("cleo", "ben", pause=1.0)]
    assert starts(turns, [5.0, 1.0, 1.0])[2] == pytest.approx(LEAD_S + 1.0 + 1.0)


def test_waiting_for_a_line_that_comes_later():
    turns = [waits("ada", "ben"), Turn("ben"), Turn("cleo")]
    ada, ben, cleo = schedule(turns, [1.0, 2.0, 1.0])
    assert ben.start == LEAD_S
    assert ada.start == pytest.approx(ben.end + GAP_S)
    assert cleo.start == pytest.approx(ada.end + GAP_S)


def test_lines_between_one_that_waits_and_its_partner_go_first():
    turns = [waits("ada", "cleo"), Turn("ben"), Turn("cleo")]
    ada, ben, cleo = schedule(turns, [1.0, 1.0, 1.0])
    assert ben.start < cleo.start < ada.start


def test_together_with_a_line_that_comes_later():
    assert starts([together("ada", "ben"), Turn("ben")], [1.0, 2.0]) == [LEAD_S, LEAD_S]


def test_together_can_start_a_little_later():
    assert starts([Turn("ada"), together("ben", "ada", 0.5)], [2.0, 1.0])[1] == LEAD_S + 0.5


def test_three_who_name_each_other_start_together():
    turns = [Turn("ben"), together("ada", "ben"), together("ben", "cleo"), together("cleo", "ben")]
    assert not find_troubles(turns)
    times = starts(turns, [1.0, 1.0, 1.0, 1.0])
    assert times[1] == times[2] == times[3] > times[0]


def test_nobody_says_two_lines_at_once():
    turns = [Turn("ada"), together("ben", "ada"), waits("ada", "ben")]
    slots = schedule(turns, [5.0, 1.0, 1.0])
    assert slots[2].start == pytest.approx(slots[0].end)


# --- cues that cannot work --------------------------------------------------------------------


def test_a_partner_without_a_line():
    assert faults([waits("ada", "ben")]) == {0: Fault.SAYS_NOTHING}


def test_lines_that_wait_for_each_other():
    turns = [Turn("cleo"), waits("ada", "ben"), waits("ben", "ada")]
    troubles = find_troubles(turns)
    assert {index: trouble.turns for index, trouble in troubles.items()} == {1: (1, 2), 2: (1, 2)}


def test_waiting_for_the_end_of_a_line_that_one_cuts_off_oneself():
    turns = [waits("ada", "ben"), Turn("ben"), cuts("ada", "ben")]
    assert faults(turns) == {0: Fault.CIRCLE, 2: Fault.CIRCLE}


def test_cues_that_cannot_work_count_as_left_out():
    turns = [waits("ada", "ben"), waits("ben", "ada")]
    assert starts(turns, [1.0, 1.0]) == starts([Turn("ada"), Turn("ben")], [1.0, 1.0])
