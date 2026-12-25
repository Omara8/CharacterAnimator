"""The 2D puppet screens, from chosen pictures to saved joints."""

import os
import time

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.config import OutputSettings
from characteranimator.puppet.check import check_puppet
from characteranimator.puppet.rig import load_rig
from characteranimator.window import puppet_rig
from characteranimator.window.background import Background
from characteranimator.window.puppet_screen import PuppetScreen
from characteranimator.window.unsaved_joints import Leaving
from dropping import drop_on
from test_app_puppet import draw_parts


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def screen(tmp_path):
    library = CharacterLibrary(
        tmp_path / "library",
        {CharacterKind.PUPPET: lambda folder: check_puppet(folder, OutputSettings())},
    )
    background = Background()
    screen = PuppetScreen(library, OutputSettings, background)
    screen.resize(1000, 700)
    screen.show()
    screen.ends = []
    screen.finished.connect(screen.ends.append)
    screen.closed.connect(lambda: screen.ends.append("closed"))
    yield screen
    screen._rig.close_puppet()
    background.close()


def wait_for(ready):
    deadline = time.monotonic() + 30
    while not ready():
        assert time.monotonic() < deadline, "took too long"
        QApplication.processEvents()
        time.sleep(0.005)


@pytest.fixture
def opened(screen, tmp_path):
    """The screen with a new puppet made from dropped pictures, showing its joints."""
    draw_parts(tmp_path / "in", ["body", "head_closed", "head_open", "upper_arm_L"])
    setup = screen._setup
    drop_on(setup, tmp_path / "in")
    wait_for(lambda: setup._pictures.rows)
    setup._name.set_text("Boxy")
    setup._make.click()
    wait_for(lambda: screen._views.currentWidget() is screen._rig)
    return screen


def drag(rig, joint, by):
    canvas = rig._canvas
    start = canvas._on_screen(canvas._joints[joint].place).toPoint()
    left = Qt.MouseButton.LeftButton
    QTest.mousePress(canvas, left, pos=start)
    QTest.mouseMove(canvas, start + by / 2)
    QTest.mouseMove(canvas, start + by)
    QTest.mouseRelease(canvas, left, pos=start + by)
    return start + by


def test_nothing_can_be_made_before_everything_needed_is_there(screen, tmp_path):
    setup = screen._setup
    assert not setup._make.isEnabled()
    draw_parts(tmp_path / "in", ["body", "head_closed", "head_open"])
    setup.add_pictures([tmp_path / "in"])
    wait_for(lambda: setup._pictures.rows)
    assert not setup._make.isEnabled()  # it has no name yet
    setup._name.set_text("Boxy")
    assert setup._make.isEnabled()
    head = next(row for row in setup._pictures.rows if row.picture.file.stem == "head_open")
    head.choose(None)
    assert not setup._make.isEnabled()
    assert setup._message.words == "Still needed: head, mouth open."
    setup.start()
    assert setup._pictures.rows == [] and not setup._make.isEnabled()


@pytest.mark.usefixtures("graphics")
def test_a_dragged_joint_follows_the_mouse_and_is_saved(opened):
    rig = opened._rig
    end = drag(rig, "arm_upper_L", QPoint(20, 30))
    shown = rig._canvas._on_screen(rig._canvas._joints["arm_upper_L"].place).toPoint()
    assert (shown - end).manhattanLength() <= 2
    rig._save.click()
    assert rig._snackbar.words.startswith("Saved")
    folder = opened._library.all()[0].folder
    assert load_rig(folder).nodes["arm_upper_L"].pivot == rig._joints.rig.nodes["arm_upper_L"].pivot
    rig.leave()
    assert opened.ends == ["Boxy"]


@pytest.mark.usefixtures("graphics")
def test_one_drag_is_one_undo(opened):
    rig = opened._rig
    before = rig._joints.rig.nodes["head"].pivot
    drag(rig, "head", QPoint(30, 10))
    rig._undo.click()
    assert rig._joints.rig.nodes["head"].pivot == before
    assert not rig._undo.isEnabled() and not rig._save.isEnabled()


@pytest.mark.usefixtures("graphics")
def test_bending_a_part_changes_the_picture_but_not_the_puppet(opened):
    rig = opened._rig
    rig._pick("arm_upper_L")
    before = rig._canvas._drawing.toImage()
    rig._slider.setValue(80)
    assert rig._canvas._drawing.toImage() != before
    assert not rig._joints.is_changed


@pytest.mark.usefixtures("graphics")
@pytest.mark.parametrize(
    ("answer", "ends", "kept"),
    [(Leaving.STAY, [], True), (Leaving.DISCARD, ["closed"], False)],
)
def test_leaving_with_unsaved_joints_asks_first(opened, monkeypatch, answer, ends, kept):
    monkeypatch.setattr(puppet_rig, "ask_before_leaving", lambda _parent: answer)
    opened.open_character("Boxy")
    drag(opened._rig, "head", QPoint(30, 10))
    opened._rig.leave()
    assert opened.ends == ends
    assert opened._rig._joints.is_changed
    assert (opened._rig._drawing is not None) is kept


@pytest.mark.usefixtures("graphics")
def test_the_arrow_keys_move_the_chosen_joint_and_undo_takes_it_back(opened):
    rig = opened._rig
    rig._pick("arm_upper_L")
    x, y = rig._joints.rig.nodes["arm_upper_L"].pivot
    drawn_x, _ = rig._canvas._joints["arm_upper_L"].place
    QTest.keyClick(rig._canvas, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert rig._canvas._joints["arm_upper_L"].place[0] == pytest.approx(drawn_x + 10, abs=0.2)
    assert rig._joints.rig.nodes["arm_upper_L"].pivot[0] > x
    rig._undo.click()
    assert rig._joints.rig.nodes["arm_upper_L"].pivot == (x, y)


@pytest.mark.usefixtures("graphics")
def test_a_joint_can_be_chosen_by_name(opened):
    rig = opened._rig
    rig._point.setCurrentIndex(rig._point.findData("arm_upper_L"))
    assert rig._canvas._chosen == "arm_upper_L"


def test_the_steps_follow_the_pictures(screen, tmp_path):
    setup, steps = screen._setup, []
    setup.stepped.connect(steps.append)
    draw_parts(tmp_path / "in", ["body", "hand_fist_L"])
    setup.add_pictures([tmp_path / "in"])
    wait_for(lambda: setup._pictures.rows)
    assert setup._pages.currentWidget() is setup._naming
    first, second = setup._pictures.rows
    first.choose(second.part)
    second.removed.emit()  # its hand shape stays on offer, because the other line uses it
    assert first.part.variant == "fist"
    first.removed.emit()
    assert setup._pages.currentWidget() is setup._choosing
    assert steps[0] == 1 and steps[-1] == 0
