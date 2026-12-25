from itertools import pairwise

import pytest

from characteranimator.performance.choosing import REMEMBERED_MOVES, SETTLE_S, GesturePlanner
from characteranimator.performance.moves import MOVES, move_named
from spoken import speech_of

REVIEW = """Hey everyone, welcome back. Today we look at a phone that costs nine hundred dollars.
First, the screen. It is bright, it is sharp, and it looks fantastic outdoors.
The battery lasts between ten and twelve hours, which is better than last year.
But the camera is a huge disappointment, and I have never been so wrong about anything.
The camera is a huge disappointment, and that is all I will say about the camera.
So who is this for? I don't know. Maybe someone who only wants to call people.
The old model gave you half of that for four hundred dollars, and nobody complained.
Everything together, wait for a sale. Thanks for watching, and see you in the next one."""


@pytest.fixture(scope="module")
def speech():
    return speech_of(REVIEW)


@pytest.fixture(scope="module", params=range(5))
def moves(speech, request):
    return GesturePlanner(request.param).plan(speech)[0]


def span(planned):
    move = move_named(planned.name)
    second = planned.time if planned.second is None else planned.second
    times = [(second if key.on_second else planned.time) + key.at for key in move.hands]
    return min(times), max(times)


def test_moves_never_overlap(moves):
    for one, other in pairwise(moves):
        assert span(other)[0] >= span(one)[1] + SETTLE_S - 0.002


def test_no_move_repeats_too_soon(moves):
    names = [move.name for move in moves]
    for index, name in enumerate(names):
        assert name not in names[max(0, index - REMEMBERED_MOVES) : index]


def test_the_same_words_do_not_get_the_same_move(moves):
    acted = [(move.word, move.name) for move in moves if move.word == "disappointment,"]
    assert len(acted) == len(set(acted)) == 2


def test_both_hands_and_both_sides_are_used(moves):
    sides = {move.mirrored for move in moves}
    oriented = [move_named(m.name).mirrored() if m.mirrored else move_named(m.name) for m in moves]
    assert sides == {True, False}
    assert any(key.left and not key.right for move in oriented for key in move.hands)
    assert any(key.right and not key.left for move in oriented for key in move.hands)


def test_moves_fit_the_words(moves):
    meanings = {(move.word, move.reason) for move in moves}
    assert ("ten", "range") in meanings
    assert ("disappointment,", "wrong") in meanings


def test_comparisons_only_get_moves_that_show_both_halves(moves):
    for planned in moves:
        assert (planned.second is not None) == (planned.reason == "range")


def test_the_body_never_stands_still_for_long(speech, moves):
    times = [move.time for move in moves]
    assert max(b - a for a, b in pairwise(times)) < 7
    assert len(moves) > speech.duration / 5


def test_a_move_tag_is_acted_out_once_where_it_begins():
    speech = speech_of("Hello there. [shrug] Who can say. It rained. It rained again. [base] Fine.")
    moves, _ = GesturePlanner(1).plan(speech)
    tagged = [move for move in moves if move.reason == "tag"]
    assert [(move.name, move.word) for move in tagged] == [("shrug", "Who")]


@pytest.mark.parametrize("move", MOVES, ids=lambda move: move.name)
def test_every_move_can_be_asked_for_by_tag(move):
    speech = speech_of(f"It rained on the town. [{move.name.upper()}] It rained on the town.")
    moves, _ = GesturePlanner(1).plan(speech)
    assert move.name in [planned.name for planned in moves if planned.reason == "tag"]


def test_an_unknown_tag_changes_nothing():
    plain, _ = GesturePlanner(1).plan(speech_of("I will never do that again."))
    tagged, _ = GesturePlanner(1).plan(speech_of("[wobbly] I will never do that again."))
    assert plain == tagged


def test_an_idle_hand_goes_down_when_the_other_one_takes_over(speech):
    moves, relaxes = GesturePlanner(3).plan(speech)
    up = [False, False]
    events = [(relax.time, relax) for relax in relaxes] + [(span(m)[0], m) for m in moves]
    for _, event in sorted(events, key=lambda item: item[0]):
        if hasattr(event, "left"):
            up = [False, False]
            continue
        move = move_named(event.name)
        move = move.mirrored() if event.mirrored else move
        uses = [any(k.left for k in move.hands), any(k.right for k in move.hands)]
        assert not any(raised and not used for raised, used in zip(up, uses, strict=True))
        up = uses
