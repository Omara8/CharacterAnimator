"""Cards that fold open and shut."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from characteranimator.window.folding import Fold, Notice
from characteranimator.window.material.motion import Motion
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(monkeypatch):
    """A shown page with a fold of 100 pixels and a gap of 10, and a label below it."""
    monkeypatch.setattr(Motion, "is_on", True)
    content, below = QWidget(), QLabel("below")
    content.setFixedHeight(100)
    page = QWidget()
    page.fold, page.below = Fold(content, gap=10), below
    page.setLayout(column(page.fold, below, None, gap=0))
    page.resize(300, 400)
    page.show()
    QApplication.processEvents()
    yield page
    page.close()


def test_what_stands_below_glides_and_never_jumps(page):
    assert page.below.y() == 110
    page.fold.set_open(False)
    places = [page.below.y()]
    while not page.fold.isHidden() and len(places) < 200:
        QTest.qWait(10)
        places.append(page.below.y())
    assert places == sorted(places, reverse=True)
    assert places[-1] == 0
    assert any(0 < place < 110 for place in places)


def test_turning_back_half_way_ends_open(page):
    page.fold.set_open(False)
    QTest.qWait(60)
    page.fold.set_open(True)
    QTest.qWait(500)
    assert not page.fold.isHidden()
    assert page.below.y() == 110


def test_it_changes_at_once_when_nobody_can_see_it():
    fold = Fold(QLabel("words"))
    fold.set_open(False)
    assert fold.isHidden()


def test_a_notice_is_only_there_while_it_says_something():
    notice = Notice(Tone.BAD)
    assert notice.isHidden()
    notice.say("No sound", Tone.BAD)
    assert (notice.isHidden(), notice.words) == (False, "No sound")
    notice.leave()
    assert notice.isHidden()
