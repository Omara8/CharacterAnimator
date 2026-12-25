import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEventLoop, QObject
from PySide6.QtWidgets import QApplication

from characteranimator.window.material.motion import Motion, Speed


@pytest.fixture
def values(monkeypatch):
    monkeypatch.setattr(Motion, "is_on", True)
    return []


@pytest.fixture
def owner():
    QApplication.instance() or QApplication([])
    return QObject()


def finish(motion):
    waiting = QEventLoop()
    motion.finished.connect(waiting.quit)
    waiting.exec()


def test_a_movement_only_goes_towards_its_goal(owner, values):
    motion = Motion(owner, values.append, Speed.QUICK)
    motion.glide_to(1)
    finish(motion)
    motion.glide_to(0)
    finish(motion)
    turn = values.index(1)
    assert values[: turn + 1] == sorted(values[: turn + 1])
    assert values[turn:] == sorted(values[turn:], reverse=True)
    assert values[-1] == 0


def test_an_interrupted_movement_goes_on_from_where_it_is(owner, values):
    motion = Motion(owner, values.append, Speed.QUICK)
    motion.jump_to(0.4)
    motion.glide_to(1)
    motion.glide_to(0)
    assert max(values) == pytest.approx(0.4)


def test_without_movement_it_is_there_at_once(owner, values, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", False)
    Motion(owner, values.append).glide_to(1)
    assert values == [1]
