"""The Material 3 inputs: they behave like Qt's own kinds, and tell when they are used."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QEvent, QPoint, QPointF, QSignalBlocker, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QButtonGroup, QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.checkbox import Checkbox
from characteranimator.window.material.dropdown import Dropdown
from characteranimator.window.material.fields import SearchField, TextArea, TextField
from characteranimator.window.material.menu import Menu
from characteranimator.window.material.motion import Motion
from characteranimator.window.material.radio import RadioButton
from characteranimator.window.material.slider import Slider
from characteranimator.window.material.switch import Switch
from characteranimator.window.theme import STYLE_SHEET

LEFT = Qt.MouseButton.LeftButton


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    before = application.styleSheet()
    application.setStyleSheet(STYLE_SHEET)
    yield application
    application.setStyleSheet(before)


@pytest.fixture
def show(app, monkeypatch):
    """Puts controls under each other on a page and shows it, without movement."""
    monkeypatch.setattr(Motion, "is_on", False)
    pages = []

    def put(*controls: QWidget) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        for control in controls:
            layout.addWidget(control)
        page.resize(400, page.sizeHint().height())
        page.show()
        app.processEvents()
        pages.append(page)
        return page

    yield put
    for page in pages:
        page.close()


def wheel(control: QWidget) -> QWheelEvent:
    middle = QPointF(control.rect().center())
    return QWheelEvent(
        middle,
        control.mapToGlobal(middle),
        QPoint(),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


def has_colour(control: QWidget, colour: str) -> bool:
    image = control.grab().toImage()
    places = ((x, y) for x in range(image.width()) for y in range(image.height()))
    return any(image.pixelColor(x, y).name() == colour for x, y in places)


@pytest.mark.parametrize("kind", [Switch, RadioButton, Checkbox])
def test_a_tick_is_set_by_mouse_and_by_keyboard(show, kind):
    by_mouse, by_keyboard = kind("Walks in"), kind()
    group = QButtonGroup(exclusive=False)
    group.addButton(by_mouse)
    group.addButton(by_keyboard)
    show(by_mouse, by_keyboard)
    clicked = []

    def note(on: bool) -> None:
        clicked.append(on)

    by_mouse.clicked.connect(note)
    QTest.mouseClick(by_mouse, LEFT, pos=by_mouse.rect().center())  # on the words
    QTest.keyClick(by_keyboard, Qt.Key.Key_Space)
    assert clicked == [True]
    assert by_mouse.isChecked()
    assert by_keyboard.isChecked()


@pytest.mark.parametrize("kind", [Switch, RadioButton, Checkbox])
def test_a_tick_set_in_silence_is_painted(show, kind):
    control = kind()
    show(control)
    assert not has_colour(control, scheme.PRIMARY)
    with QSignalBlocker(control):
        control.setChecked(True)
    assert has_colour(control, scheme.PRIMARY)


def test_only_one_radio_button_of_a_group_is_chosen(show):
    first, second = RadioButton(), RadioButton()
    group = QButtonGroup()
    group.addButton(first)
    group.addButton(second)
    show(first, second)
    first.click()
    second.click()
    assert not first.isChecked()
    assert not has_colour(first, scheme.PRIMARY)


def test_clicking_the_track_goes_there_and_is_one_drag(show):
    slider = Slider(0, 1000)
    show(slider)
    moved, released = [], []
    slider.sliderMoved.connect(moved.append)
    slider.sliderReleased.connect(lambda: released.append(slider.value()))
    QTest.mousePress(slider, LEFT, pos=slider.rect().center())
    assert moved == [slider.value()]
    assert abs(slider.value() - 500) < 10
    assert not released
    QTest.mouseRelease(slider, LEFT, pos=slider.rect().center())
    assert released == moved


def test_the_bubble_says_the_value_in_its_own_words(show):
    slider = Slider(0, 60_000)
    slider.set_value_words(lambda value: f"{value // 1000} seconds")
    show(slider)
    QTest.mousePress(slider, LEFT, pos=QPoint(slider.width(), 5))
    assert slider._bubble.isVisible()
    assert slider._bubble.words == "60 seconds"
    QTest.mouseRelease(slider, LEFT)
    assert not slider._bubble.isVisible()


def test_a_key_on_a_slider_is_saved_like_a_drag(show):
    slider = Slider(0, 10)
    show(slider)
    told = []
    slider.sliderMoved.connect(told.append)
    slider.sliderReleased.connect(lambda: told.append("released"))
    QTest.keyClick(slider, Qt.Key.Key_Right)
    assert told == [1, "released"]


def test_a_slider_without_a_range_can_be_shown_and_clicked(show):
    slider = Slider(0, 0)
    show(slider)
    QTest.mouseClick(slider, LEFT)
    slider.grab()
    assert slider.value() == 0


def test_the_wheel_changes_no_value(show):
    slider, dropdown = Slider(0, 10), Dropdown()
    dropdown.addItems(["One", "Two"])
    show(slider, dropdown)
    for control in (slider, dropdown):
        event = wheel(control)
        QApplication.sendEvent(control, event)
        assert not event.isAccepted()
    assert (slider.value(), dropdown.currentIndex()) == (0, 0)


@pytest.mark.parametrize("room_for_error", [False, True])
def test_an_error_does_not_change_the_height(show, room_for_error):
    field = TextField("Name", room_for_error=room_for_error)
    show(field)
    before = field.sizeHint(), field.height()
    field.set_error("Please type a name")
    assert (field.sizeHint(), field.height()) == before
    assert field.toolTip() == field.line.accessibleDescription() == "Please type a name"
    assert has_colour(field, scheme.ERROR)
    field.set_error("")
    assert not has_colour(field, scheme.ERROR)


def test_the_placeholder_waits_until_the_label_has_moved_away(show):
    field, other = TextField("Name", "For example Anna"), TextField("", "No label")
    page = show(other, field)
    assert field.line.placeholderText() == ""
    assert other.line.placeholderText() == "No label"
    page.activateWindow()
    field.setFocus()
    QApplication.processEvents()
    assert field.line.hasFocus()
    assert field.line.placeholderText() == "For example Anna"
    assert field.line.accessibleName() == "Name"


def test_a_label_glides_but_never_through_words(show, monkeypatch):
    field = TextField("Name", "For example Anna")
    page = show(TextField("Other"), field)
    monkeypatch.setattr(Motion, "is_on", True)
    page.activateWindow()
    field.setFocus()
    field.grab()
    assert field.line.placeholderText() == ""
    QTest.qWait(400)
    assert field.line.placeholderText() == "For example Anna"
    field.line.clearFocus()
    QTest.qWait(400)
    field.set_text("Anna")
    field.grab()
    assert field._outline.label_is_away


def test_a_search_tells_every_change_and_can_be_emptied(show):
    search = SearchField("Search videos")
    show(search)
    told = []
    search.changed.connect(told.append)
    QTest.keyClicks(search.line, "ab")
    QTest.mouseClick(search._clear, LEFT)
    search.set_text("c")
    QTest.keyClick(search.line, Qt.Key.Key_Escape)
    assert told == ["a", "ab", "", "c", ""]
    assert search._clear.isHidden()


def test_a_text_area_keeps_its_words_and_scrolls(show):
    area = TextArea()
    area.setFixedHeight(100)
    show(area)
    area.setPlainText("Hello.\n" * 50)
    assert area.verticalScrollBar().maximum() > 0
    assert area.toPlainText().count("Hello.") == 50


def test_a_dropdown_finds_its_values_and_tells_a_choice(show):
    dropdown = Dropdown("Framing")
    dropdown.addItem("Face", "face")
    dropdown.addItem("Full body", "full")
    show(dropdown)
    told = []
    dropdown.activated.connect(lambda _line: told.append(dropdown.currentData()))
    assert dropdown.findData("full") == 1
    QTest.keyClick(dropdown, Qt.Key.Key_Return)
    assert dropdown.view().isVisible()
    QTest.keyClick(dropdown.view(), Qt.Key.Key_Down)
    QTest.keyClick(dropdown.view(), Qt.Key.Key_Return)
    assert told == ["full"]
    assert not dropdown.view().isVisible()


def test_an_open_list_fits_its_longest_line_and_scrolls(show):
    dropdown = Dropdown()
    words = "A line longer than its box"
    dropdown.addItems([words, *(f"Line {number}" for number in range(30))])
    dropdown.setFixedWidth(120)
    show(dropdown)
    dropdown.setCurrentIndex(20)
    dropdown.showPopup()
    view = dropdown.view()
    popup = view.window()
    assert popup.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert popup.windowFlags() & Qt.WindowType.NoDropShadowWindowHint
    assert view.viewport().width() >= view.sizeHintForColumn(0)
    assert view.verticalScrollBar().isVisible()
    assert view.viewport().rect().contains(view.visualRect(view.currentIndex()))
    assert popup.grab().toImage().pixelColor(0, 0).alpha() == 0
    dropdown.hidePopup()


def test_a_dropdown_makes_room_for_new_words(show):
    dropdown = Dropdown()
    show(dropdown)
    dropdown.addItem("Short")
    before = dropdown.sizeHint().width()
    dropdown.addItem("Something that is much longer")
    assert dropdown.sizeHint().width() > before


def test_a_dropdown_can_be_thrown_away_while_it_is_open(show, app):
    dropdown = Dropdown()
    dropdown.addItem("Only")
    show(dropdown)
    dropdown.showPopup()
    dropdown.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_a_menu_runs_its_actions(show):
    menu = Menu(show())
    done = []
    menu.add("Rename", Drawing.PENCIL, lambda: done.append("rename"))
    last = menu.add("Cut & delete", None, lambda: done.append("delete"), danger=True)
    menu.popup(QPoint(5, 5))
    QTest.keyClick(menu, Qt.Key.Key_Down)
    QTest.keyClick(menu, Qt.Key.Key_Return)
    menu.popup(QPoint(5, 5))
    assert menu.grab().toImage().pixelColor(0, 0).alpha() == 0
    assert has_colour(menu, scheme.ERROR)
    QTest.mouseClick(menu, LEFT, pos=menu.actionGeometry(last).center())
    assert done == ["rename", "delete"]


def test_a_menu_that_is_longer_than_the_screen_scrolls(show, app):
    menu = Menu(show())
    for number in range(60):
        last = menu.add(f"Line {number}", None, lambda: None)
    menu.popup(QPoint(5, 5))
    assert menu.height() <= app.primaryScreen().geometry().height()
    menu.setActiveAction(last)
    menu.grab()
    assert menu.rect().contains(menu.actionGeometry(last))
    menu.close()
