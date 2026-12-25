"""The collection of moods and moves beside the script: finding, pressing, pictures, movement."""

import os

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from characteranimator.performance.limbs import WRIST_LIMIT
from characteranimator.performance.moves import MOVES, move_named
from characteranimator.performance.tags import direction_tags, usable_tags
from characteranimator.window.figure_pose import FOREARM, UPPER_ARM
from characteranimator.window.material.motion import Motion
from characteranimator.window.move_acting import MoveActing
from characteranimator.window.tag_card import TagCard
from characteranimator.window.tag_list import HOW_TO, TagList
from characteranimator.window.tag_shelf import LATELY

LISTED = [*direction_tags(), *usable_tags()]


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def asked():
    return []


@pytest.fixture
def tags(asked):
    panel = TagList(asked.append)
    panel.resize(panel.width(), 600)
    panel.show()
    QApplication.processEvents()
    yield panel
    panel.close()


def names(shelf):
    return [card.tag.name for card in shelf.shown]


def test_every_mood_and_move_has_a_card_under_its_heading(tags):
    for kind, shelf in tags._shelves.items():
        expected = [tag for tag in LISTED if tag.kind == kind]
        assert names(shelf) == [tag.name for tag in expected]
        assert shelf.group_names == list(dict.fromkeys(tag.group for tag in expected))


def test_no_card_opens_a_window_of_its_own(asked):
    before = set(QApplication.topLevelWidgets())
    panel = TagList(asked.append)
    new = {widget for widget in QApplication.topLevelWidgets() if not widget.isHidden()} - before
    assert not new
    panel.close()


def test_the_search_covers_names_and_descriptions_of_both_sides(tags):
    tags._search.set_text("Crooked SMILE")
    assert names(tags._shelves["mood"]) == ["smug"]
    tags._search.set_text("  shrug ")
    found = names(tags._shelves["move"])
    assert "half a shrug" in found
    for name in found:
        assert "shrug" in f"{name} {move_named(name).about}".lower()
    tags._search.set_text("")
    assert len(tags._shelves["move"].shown) == len(MOVES) + len(direction_tags())


def test_the_search_says_where_to_look_when_this_side_has_nothing(tags):
    tags._search.set_text("half a shrug")
    assert tags._pages.currentWidget() is tags._none
    assert tags._nothing.text() == "No mood fits this search."
    assert tags._show_other.text() == "Show 1 move"
    tags._show_other.click()
    assert tags._pages.currentWidget() is tags._shelves["move"]
    tags._search.set_text("no such thing")
    assert tags._nothing.text() == "No mood or move fits this search."
    assert tags._show_other.isHidden()


def test_going_to_a_group_scrolls_to_its_heading(tags, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", False)
    tags._open("move")
    QApplication.processEvents()
    shelf = tags._shelves["move"]
    name = shelf.group_names[3]
    shelf.go_to(name)
    card = next(card for card in shelf.shown if card.tag.group == name)
    assert not card.visibleRegion().isEmpty()


def test_a_card_works_with_the_keyboard_and_tells_what_it_is(tags, asked):
    card = tags._shelves["mood"].shown[2]
    assert card.accessibleDescription() == card.tag.description
    card.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(card, Qt.Key.Key_Return)
    assert asked == [card.text()] == [card.tag.name]


def test_used_tags_come_first_the_next_time(tags):
    shelf = tags._shelves["mood"]
    for name in ("sad", "smug", "sad"):
        next(card for card in shelf.shown if card.tag.name == name).click()
    assert LATELY not in shelf.group_names  # it would push the cards away under the mouse
    tags._open("move")
    tags._open("mood")
    assert shelf.group_names[0] == LATELY
    assert [card.tag.name for card in shelf._lately.shown] == ["sad", "smug"]
    tags._search.set_text("sad")
    assert LATELY not in shelf.group_names


@pytest.mark.parametrize("tag", LISTED, ids=lambda tag: tag.name)
def test_every_tag_has_a_picture_that_fits_and_can_be_played(tag):
    card = TagCard(tag)
    card.resize(card.sizeHint())
    still = card.grab().toImage()
    card.show_moment(card.picture.seconds / 2)
    card.grab()
    card.show_moment(None)
    assert card.grab().toImage() == still
    colours = {
        still.pixel(x, y)
        for x in range(0, still.width(), 2)
        for y in range(0, card._size.picture, 2)
    }
    assert len(colours) > 8


@pytest.mark.parametrize("move", MOVES, ids=lambda move: move.name)
def test_arms_in_the_pictures_keep_their_length_and_wrists_their_limit(move):
    acting = MoveActing(move)
    moments = [acting.moment(seconds) for seconds in np.linspace(0, acting.seconds, 12)]
    for figure in (acting.still, *moments):
        for arm in figure.arms.values():
            forearm = arm.wrist - arm.elbow
            palm = arm.knuckles.mean(axis=0) - arm.wrist
            assert np.linalg.norm(arm.elbow - arm.shoulder) == pytest.approx(UPPER_ARM)
            assert np.linalg.norm(forearm) == pytest.approx(FOREARM)
            straight = forearm @ palm / np.linalg.norm(forearm) / np.linalg.norm(palm)
            assert np.arccos(np.clip(straight, -1, 1)) <= WRIST_LIMIT + 0.01


def test_a_move_plays_while_looked_at_and_stops_when_hidden(tags, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", True)
    tags._open("move")
    tags._pages._curtain.drop()
    QApplication.processEvents()
    card = tags._shelves["move"].shown[0]
    QApplication.sendEvent(card, QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason))
    assert tags._about.text() == card.tag.description
    QTest.qWait(300)
    assert tags._about.is_playing and card._moment is not None
    tags.hide()
    assert not tags._about.is_playing and card._moment is None
    assert tags._about.text() == HOW_TO


def test_nothing_plays_when_movement_is_switched_off(tags, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", False)
    card = tags._shelves["mood"].shown[0]
    card.noticed.emit(True)
    assert not tags._about.is_playing
    assert tags._about.text() == card.tag.description
