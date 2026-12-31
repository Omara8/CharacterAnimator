"""The Material 3 surfaces: pages, scrolling, progress, messages, dialogs, cards and lists."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from characteranimator.window.icons import Drawing
from characteranimator.window.material import dialogs
from characteranimator.window.material.card import Card, ClickCard, words_label
from characteranimator.window.material.chips import Banner, StatusChip
from characteranimator.window.material.empty_state import EmptyState
from characteranimator.window.material.list_item import ListItem
from characteranimator.window.material.motion import Motion
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.theme import Tone
from motions import steps_of

LEFT = Qt.MouseButton.LeftButton


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(params=[True, False], ids=["moving", "still"])
def any_motion(request, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", request.param)


@pytest.fixture
def moving(monkeypatch):
    monkeypatch.setattr(Motion, "is_on", True)


@pytest.fixture
def still(monkeypatch):
    monkeypatch.setattr(Motion, "is_on", False)


@pytest.fixture
def window():
    result = QWidget()
    result.resize(800, 600)
    result.show()
    yield result
    result.close()


@pytest.fixture
def stack(window):
    result = PageStack()
    for name in ("one", "two", "three"):
        result.addWidget(QLabel(name))
    QVBoxLayout(window).addWidget(result)
    QApplication.processEvents()
    return result


def turn_wheel(target: QWidget, angle: int, pixels: int = 0) -> bool:
    """True when somebody used it."""
    event = QWheelEvent(
        QPointF(5, 5),
        QPointF(target.mapToGlobal(QPoint(5, 5))),
        QPoint(0, pixels),
        QPoint(0, angle),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(target, event)
    return event.isAccepted()


def tall_area(window: QWidget, *parts: QWidget) -> ScrollArea:
    layout = QVBoxLayout()
    for part in parts:
        layout.addWidget(part)
    filler = QWidget()
    filler.setFixedHeight(3000)
    layout.addWidget(filler)
    area = ScrollArea(layout)
    QVBoxLayout(window).addWidget(area)
    QApplication.processEvents()
    return area


def when_open(act) -> list[QWidget]:
    """Run `act` on the next dialog; gives a list the dialog appears in."""
    seen = []

    def go():
        dialog = QApplication.activeModalWidget()
        seen.append(dialog)
        act(dialog)

    QTimer.singleShot(0, go)
    return seen


def press(words: str):
    def act(dialog: QWidget) -> None:
        next(b for b in dialog.findChildren(QPushButton) if b.text() == words).click()

    return act


@pytest.mark.usefixtures("moving")
def test_a_page_is_current_at_once_and_the_movement_ends(stack):
    stack.show_page(stack.widget(1))
    assert stack.currentWidget() is stack.widget(1)
    assert stack.is_moving
    QTest.qWait(400)
    assert not stack.is_moving
    assert stack.widget(1).isVisible()


@pytest.mark.usefixtures("moving")
def test_a_second_change_during_a_movement_ends_on_the_last_page(stack):
    stack.show_page(stack.widget(1))
    QTest.qWait(60)
    stack.show_page(stack.widget(2))
    assert stack.is_moving
    QTest.qWait(400)
    assert stack.currentWidget() is stack.widget(2)
    assert not stack.is_moving


@pytest.mark.usefixtures("moving")
def test_going_back_to_the_page_on_its_way_out(stack):
    stack.show_page(stack.widget(1))
    QTest.qWait(60)
    stack.show_page(stack.widget(0))
    QTest.qWait(400)
    assert stack.currentWidget() is stack.widget(0)
    assert not stack.is_moving


@pytest.mark.usefixtures("moving")
def test_the_movement_ends_when_the_stack_gets_another_size_as_it_begins(stack, window):
    above = QWidget()
    window.layout().insertWidget(0, above)
    QApplication.processEvents()
    height = stack.height()
    stack.currentChanged.connect(lambda _index: above.setMinimumHeight(100))
    stack.show_page(stack.widget(1))
    assert stack.height() < height
    assert stack.is_moving
    QTest.qWait(400)
    assert not stack.is_moving


@pytest.mark.parametrize(
    "interrupt",
    [
        lambda stack, _window: stack.setCurrentWidget(stack.widget(2)),
        lambda _stack, window: window.resize(700, 500),
        lambda _stack, window: window.hide(),
    ],
    ids=["jump", "resize", "hide"],
)
@pytest.mark.usefixtures("moving")
def test_nothing_stays_over_the_page_after_an_interruption(stack, window, interrupt):
    stack.show_page(stack.widget(1))
    interrupt(stack, window)
    QApplication.processEvents()
    assert not stack.is_moving


@pytest.mark.usefixtures("moving")
def test_a_page_simply_appears_when_asked_or_when_nobody_sees_it(stack, window):
    stack.show_page(stack.widget(1), glide=False)
    assert not stack.is_moving
    window.hide()
    stack.show_page(stack.widget(2))
    assert not stack.is_moving
    assert stack.currentWidget() is stack.widget(2)


@pytest.mark.usefixtures("moving")
def test_wheel_steps_glide_and_add_up(window):
    area = tall_area(window)
    bar = area.verticalScrollBar()
    step = QApplication.wheelScrollLines() * bar.singleStep()
    seen = []
    bar.valueChanged.connect(seen.append)
    assert turn_wheel(area.viewport(), -120)
    turn_wheel(area.viewport(), -120)
    for _ in steps_of(bar._way):
        pass
    assert bar.value() == 2 * step
    assert seen == sorted(seen)
    assert len(seen) > 2


@pytest.mark.usefixtures("moving")
def test_a_touchpad_moves_directly(window):
    area = tall_area(window)
    bar = area.verticalScrollBar()
    turn_wheel(area.viewport(), -30, pixels=-17)
    assert bar.value() == 17
    turn_wheel(area.viewport(), -30)
    assert bar.value() == 17 + QApplication.wheelScrollLines() * bar.singleStep() // 4


@pytest.mark.usefixtures("moving")
def test_nothing_moves_at_the_end(window):
    area = tall_area(window)
    assert not turn_wheel(area.viewport(), 120)
    QTest.qWait(50)
    assert area.verticalScrollBar().value() == 0


@pytest.mark.usefixtures("moving")
def test_moving_the_bar_by_hand_ends_the_glide(window):
    bar = tall_area(window).verticalScrollBar()
    bar.glide_to(1000)
    QTest.qWait(50)
    bar.setValue(20)
    QTest.qWait(300)
    assert bar.value() == 20


@pytest.mark.usefixtures("any_motion")
def test_the_keyboard_scrolls(window):
    area = tall_area(window)
    bar = area.verticalScrollBar()
    for key, place in (
        (Qt.Key.Key_PageDown, bar.pageStep()),
        (Qt.Key.Key_End, bar.maximum()),
        (Qt.Key.Key_Home, 0),
    ):
        QTest.keyClick(area, key)
        QTest.qWait(300 if Motion.is_on else 0)
        assert bar.value() == place


@pytest.mark.usefixtures("still")
def test_a_text_inside_keeps_the_wheel(window):
    writing = QPlainTextEdit("line\n" * 100)
    writing.setFixedHeight(100)
    area = tall_area(window, writing)
    turn_wheel(writing.viewport(), -120)
    assert writing.verticalScrollBar().value() > 0
    assert area.verticalScrollBar().value() == 0


@pytest.mark.usefixtures("still")
def test_an_area_without_anything_to_scroll_leaves_the_wheel_to_others(window):
    area = ScrollArea(QVBoxLayout())
    QVBoxLayout(window).addWidget(area)
    QApplication.processEvents()
    assert not turn_wheel(area.viewport(), -120)


@pytest.mark.usefixtures("still")
def test_an_area_in_an_area_hands_the_wheel_on_once(window):
    inner = ScrollArea(QVBoxLayout())
    inner.setFixedHeight(100)
    bar = tall_area(window, inner).verticalScrollBar()
    place = inner.mapTo(window, QPoint(20, 20))
    QTest.wheelEvent(window.windowHandle(), QPointF(place), QPoint(0, -120))
    QApplication.processEvents()
    assert bar.value() == QApplication.wheelScrollLines() * bar.singleStep()


@pytest.mark.usefixtures("moving")
def test_endless_progress_rests_while_hidden(window):
    progress = LinearProgress()
    progress.setParent(window)
    progress.set_busy(True)
    assert not progress._clock.is_moving
    progress.show()
    assert progress._clock.is_moving
    window.hide()
    assert not progress._clock.is_moving
    window.show()
    assert progress._clock.is_moving
    progress.set_fraction(2)
    assert not progress._clock.is_moving
    assert (progress.fraction, progress.accessibleDescription()) == (1, "100%")


@pytest.mark.usefixtures("any_motion")
def test_a_message_can_be_undone_and_leaves(window):
    undone = []
    bar = Snackbar(window)
    bar.say("First")
    bar.say("Deleted", "Undo", lambda: undone.append(1))
    QTest.qWait(400)
    assert bar.words == "Deleted"
    assert window.rect().contains(bar.geometry())
    window.resize(500, 400)
    QApplication.processEvents()
    assert window.rect().contains(bar.geometry())
    press("Undo")(bar)
    QTest.qWait(400)
    assert undone == [1]
    assert not bar.isVisible()


@pytest.mark.parametrize("danger", [True, False])
@pytest.mark.usefixtures("any_motion")
def test_enter_never_confirms_a_dangerous_question(window, danger):
    when_open(lambda dialog: QTest.keyClick(dialog, Qt.Key.Key_Return))
    assert dialogs.ask(window, "Delete?", "It is gone then.", "Delete", danger) is not danger


@pytest.mark.parametrize(("words", "answer"), [("Delete", True), ("Cancel", False)])
@pytest.mark.usefixtures("any_motion")
def test_a_question_without_a_window(words, answer):
    when_open(press(words))
    assert dialogs.ask(None, "Delete?", "It is gone then.", "Delete", danger=True) is answer


@pytest.mark.usefixtures("any_motion")
def test_escape_cancels_and_the_focus_returns(window):
    button = QPushButton("Rename", window)
    button.show()
    window.activateWindow()
    button.setFocus()
    seen = when_open(lambda dialog: QTest.keyClick(dialog, Qt.Key.Key_Escape))
    assert dialogs.ask_text(window, "Rename", "New name", "Rename", "News") is None
    assert not seen[0].isVisible()
    assert QApplication.focusWidget() is button


@pytest.mark.usefixtures("still")
def test_a_typed_answer_starts_selected_and_is_never_empty(window):
    def type_name(dialog: QWidget) -> None:
        line = dialog.focusWidget()
        assert line.selectedText() == "News"
        line.clear()
        QTest.keyClick(line, Qt.Key.Key_Return)
        assert dialog.isVisible()
        QTest.keyClicks(line, " Weather ")
        QTest.keyClick(line, Qt.Key.Key_Return)

    when_open(type_name)
    assert dialogs.ask_text(window, "Rename", "New name", "Rename", "News") == "Weather"


@pytest.mark.usefixtures("still")
def test_a_dialog_covers_its_window_and_follows_it(window):
    def check(dialog: QWidget) -> None:
        assert dialog.geometry() == window.geometry()
        window.resize(900, 650)
        QApplication.processEvents()
        assert dialog.geometry() == window.geometry()
        dialog.accept()

    seen = when_open(check)
    dialogs.tell(window, "Done", "All is well.")
    assert seen


@pytest.mark.usefixtures("any_motion")
def test_a_dialog_can_be_closed_and_shown_again(window):
    dialog = dialogs.Dialog("Again", window)
    for _ in range(2):
        when_open(lambda opened: opened.accept())
        assert dialog.exec() == dialog.DialogCode.Accepted


def test_a_chip_and_a_notice_keep_the_words_they_were_given():
    path = "folder\\" + "x" * 100
    for kind in (StatusChip, Banner):
        label = kind("", Tone.QUIET)
        label.show_words(path, Tone.BAD)
        assert label.words == path


def test_a_long_path_fits_in_a_notice():
    banner = Banner("folder\\" + "x" * 300, Tone.BAD)
    assert banner.minimumSizeHint().width() < 400
    assert banner.heightForWidth(400) > banner.heightForWidth(4000)


def test_a_notice_is_exactly_as_high_as_its_words(window):
    banner = Banner("Saved", Tone.GOOD)
    QVBoxLayout(window).addWidget(banner)
    for words in ("Saved", "Many words. " * 40, "Saved"):
        banner.show_words(words, Tone.GOOD)
        for width in (300, 800):
            window.resize(width, 600)
            QApplication.processEvents()
            assert banner.height() == banner.heightForWidth(banner.width())


def clickable_things() -> list[QWidget]:
    inside = QVBoxLayout()
    inside.addWidget(words_label("Words", Type.BODY))
    return [ClickCard(inside), ListItem("Words", clickable=True)]


@pytest.mark.parametrize("which", [0, 1], ids=["card", "line"])
@pytest.mark.usefixtures("any_motion")
def test_a_whole_card_or_line_can_be_pressed(window, which):
    thing = clickable_things()[which]
    QVBoxLayout(window).addWidget(thing)
    QApplication.processEvents()
    presses = []
    thing.pressed.connect(lambda: presses.append(1))
    QTest.mouseClick(thing.findChild(QLabel), LEFT)
    QTest.keyClick(thing, Qt.Key.Key_Return)
    QTest.keyClick(thing, Qt.Key.Key_Space)
    assert len(presses) == 3
    QTest.mousePress(thing, LEFT)
    QTest.mouseRelease(thing, LEFT, pos=QPoint(-50, -50))
    assert len(presses) == 3


def test_a_button_in_a_card_does_not_press_the_card(window):
    layout, button = QVBoxLayout(), QPushButton("Open")
    layout.addWidget(button)
    card = ClickCard(layout)
    QVBoxLayout(window).addWidget(card)
    presses = []
    card.pressed.connect(lambda: presses.append(1))
    QTest.mouseClick(button, LEFT)
    assert not presses


def test_an_ordinary_line_cannot_be_pressed(window):
    line = ListItem("Title", "Note")
    QVBoxLayout(window).addWidget(line)
    presses = []
    line.pressed.connect(lambda: presses.append(1))
    QTest.mouseClick(line, LEFT)
    QTest.keyClick(line, Qt.Key.Key_Return)
    assert not presses
    assert line.minimumHeight() == 72


@pytest.mark.usefixtures("any_motion")
def test_a_chosen_card_knows_it():
    card = Card()
    card.set_chosen(True)
    assert card.is_chosen


def test_an_empty_place_shows_all_its_words(window):
    empty = EmptyState(Drawing.VIDEO, "Nothing here", "Many words. " * 30, QPushButton("New"))
    QVBoxLayout(window).addWidget(empty)
    QApplication.processEvents()
    for label in empty.findChildren(QLabel):
        if label.text():
            assert label.height() >= label.heightForWidth(label.width())
