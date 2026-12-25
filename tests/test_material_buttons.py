"""The pressable controls: what a click, a key and too little room do to them."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Button, FloatingButton, IconButton, Look
from characteranimator.window.material.motion import Motion
from characteranimator.window.material.navigation import NARROW, WIDE, NavigationMenu
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.material.tabs import Tabs

LONG = {
    "whole": "Whole body, standing",
    "upper": "Upper body",
    "head": "Head and shoulders only",
    "auto": "Let the app choose each time",
    "film": "Film, with changing views",
}


@pytest.fixture(autouse=True)
def app(monkeypatch):
    monkeypatch.setattr(Motion, "is_on", False)
    return QApplication.instance() or QApplication([])


@pytest.fixture
def show(app):
    shown = []

    def _show(*widgets: QWidget) -> QWidget:
        window = QWidget()
        layout = QVBoxLayout(window)
        for widget in widgets:
            layout.addWidget(widget)
        window.show()
        window.activateWindow()
        app.processEvents()
        shown.append(window)
        return window

    yield _show
    for window in shown:
        window.close()


def hover(widget: QWidget) -> None:
    middle = QPointF(widget.rect().center())
    QApplication.sendEvent(widget, QEnterEvent(middle, middle, middle))


def middle_colour(widget: QWidget, x: int = 12) -> str:
    return widget.grab().toImage().pixelColor(x, widget.height() // 2).name()


def buttons(widget: QWidget) -> list[QPushButton]:
    return widget.findChildren(QPushButton)


@pytest.mark.parametrize("key", [Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_a_button_works_with_the_mouse_and_the_keyboard(show, key):
    button, clicks = Button("Make video", Look.FILLED), []
    button.clicked.connect(lambda: clicks.append("click"))
    show(button)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QTest.keyClick(button, key)
    assert len(clicks) == 2
    button.setEnabled(False)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QTest.keyClick(button, key)
    assert len(clicks) == 2


def test_a_button_grows_with_its_words_and_drawing():
    button = Button("Go")
    narrow = button.sizeHint().width()
    button.setText("Go to the folder")
    wide = button.sizeHint().width()
    button.set_drawing(Drawing.FOLDER)
    assert narrow < wide < button.sizeHint().width()


def test_a_look_changes_the_colour(show):
    button = Button("Delete", Look.FILLED)
    show(button)
    assert middle_colour(button) == scheme.PRIMARY
    button.set_look(Look.DANGER)
    assert middle_colour(button) == scheme.ERROR_CONTAINER


def test_an_old_style_sheet_does_not_change_the_look(show, app):
    app.setStyleSheet("QPushButton { background: #ff0000; min-height: 10px; }")
    try:
        button = Button("Make", Look.TONAL)
        show(button).setFixedHeight(20)
        app.processEvents()
        assert middle_colour(button) == scheme.SECONDARY_CONTAINER
        assert button.height() == 40
    finally:
        app.setStyleSheet("")


def test_the_veil_shows_only_under_the_mouse_and_never_when_disabled(show):
    button = Button("Make", Look.FILLED)
    show(button)
    resting = middle_colour(button)
    hover(button)
    assert middle_colour(button) != resting
    QApplication.sendEvent(button, QEvent(QEvent.Type.Leave))
    assert middle_colour(button) == resting
    button.setEnabled(False)
    disabled = middle_colour(button)
    hover(button)
    assert middle_colour(button) == disabled


@pytest.mark.parametrize(
    ("reason", "ring"),
    [
        (Qt.FocusReason.TabFocusReason, 1),
        (Qt.FocusReason.ShortcutFocusReason, 1),
        (Qt.FocusReason.MouseFocusReason, 0),
        (Qt.FocusReason.OtherFocusReason, 0),
    ],
)
def test_the_focus_ring_is_only_for_the_keyboard(show, reason, ring):
    first, second = Button("One"), Button("Two")
    show(first, second)
    first.setFocus()
    second.setFocus(reason)
    assert second._layer.focus_shown == ring


def test_movement_stops_when_a_button_is_hidden_or_disabled(show, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", True)
    for stop in (QWidget.hide, lambda button: button.setEnabled(False)):
        button = Button("Make")
        button.setCheckable(True)
        show(button)
        QTest.mousePress(button, Qt.MouseButton.LeftButton)
        movements = button.findChildren(Motion)
        assert any(each.state() == Motion.State.Running for each in movements)
        stop(button)
        assert all(each.state() == Motion.State.Stopped for each in movements)


def test_a_drawing_button_is_named_after_its_tooltip():
    button = IconButton(Drawing.PLAY, "Play", checkable=True)
    assert (button.accessibleName(), button.isCheckable()) == ("Play", True)
    button.setToolTip("Pause")
    assert button.accessibleName() == "Pause"


def test_the_floating_button_keeps_its_words():
    assert FloatingButton("New video", Drawing.PLUS).text() == "New video"


def test_segmented_tells_about_a_pick_but_not_about_being_set(show):
    choices, picked = Segmented(LONG, across=3), []
    choices.picked.connect(picked.append)
    show(choices)
    choices.choose("upper")
    assert picked == []
    QTest.mouseClick(buttons(choices)[2], Qt.MouseButton.LeftButton)
    assert picked == ["head"]
    assert [each.isChecked() for each in buttons(choices)] == [False, False, True, False, False]


@pytest.mark.parametrize(("fitting", "lines"), [(3, 2), (2, 3), (1, 5)])
def test_segmented_continues_on_the_next_line(show, app, fitting, lines):
    """With just enough room for `fitting` buttons on a line, whatever font there is."""
    choices = Segmented(LONG, across=3)
    choices.setFixedWidth(Segmented(LONG, across=fitting).sizeHint().width())
    show(choices)
    app.processEvents()
    places = [each.geometry() for each in buttons(choices)]
    assert len({place.top() for place in places}) == lines
    assert all(choices.rect().contains(place) for place in places)
    assert all(each.width() >= each.sizeHint().width() for each in buttons(choices))


def test_arrow_keys_move_the_choice(show):
    choices, picked = Segmented(LONG, across=3), []
    choices.setFixedWidth(choices.sizeHint().width())
    choices.picked.connect(picked.append)
    show(choices)
    choices.choose("whole")
    first, second = buttons(choices)[:2]
    first.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(first, Qt.Key.Key_Right)
    assert picked == ["upper"]
    assert second.isChecked()
    assert second.hasFocus()


def test_the_line_goes_under_the_chosen_tab(show):
    tabs, picked = Tabs(["Script", "Voice", "Make"]), []
    tabs.picked.connect(picked.append)
    show(tabs)
    tabs.choose(1)
    assert picked == []
    QTest.mouseClick(buttons(tabs)[2], Qt.MouseButton.LeftButton)
    assert picked == [2]
    place = buttons(tabs)[2].geometry()
    line = tabs.grab().toImage()
    assert line.pixelColor(place.center().x(), tabs.height() - 2).name() == scheme.PRIMARY
    under_first = buttons(tabs)[0].geometry().center().x()
    assert line.pixelColor(under_first, tabs.height() - 2).name() != scheme.PRIMARY


def test_the_menu_can_be_wide_narrow_and_ask_for_attention(show):
    menu, picked = NavigationMenu([("Videos", Drawing.VIDEO), ("Health", Drawing.PULSE)]), []
    menu.picked.connect(picked.append)
    show(menu)
    assert menu.width() == WIDE
    menu.set_narrow(True)
    assert menu.width() == NARROW
    QTest.mouseClick(buttons(menu)[1], Qt.MouseButton.LeftButton)
    menu.choose(0)
    assert picked == [1]
    menu.set_badge(1, True)
    assert buttons(menu)[1].accessibleDescription()
    menu.set_badge(1, False)
    assert not buttons(menu)[1].accessibleDescription()


def test_a_button_can_go_away_while_it_is_pressed(show, app, monkeypatch):
    faults = []
    monkeypatch.setattr(sys, "excepthook", lambda _kind, error, _trace: faults.append(error))
    monkeypatch.setattr(sys, "unraisablehook", lambda fault: faults.append(fault.exc_value))
    button = Button("Delete")
    show(button)
    button.setFocus()
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    button.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not faults
