"""Every screen at every window size: no button may be cut off without a way to scroll to it."""

import time

import pytest

pytest.importorskip("PySide6")

from PIL import Image
from PySide6.QtCore import QRect, QSize
from PySide6.QtWidgets import (
    QApplication,
    QLineEdit,
    QPushButton,
    QWidget,
)

from characteranimator.core.finding import Finding
from characteranimator.places import PROGRAM_ROOT
from characteranimator.window.character_adding import AddCharacterDialog
from characteranimator.window.character_check_view import NewCharacter
from characteranimator.window.guide_dialog import CHARACTER_GUIDE, GuideDialog
from characteranimator.window.look import apply_look
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.restore_dialog import RestoreDialog
from characteranimator.window.window_size import TITLE_BAR, fit_to_screen
from people import Person, write_person
from reachable import assert_reachable, settle
from test_launch import app, live, page  # noqa: F401


@pytest.fixture(scope="module", autouse=True)
def look():
    """The real sizes of words and buttons. Other tests get the plain look back."""
    qt = QApplication.instance() or QApplication([])
    style, palette = qt.style().objectName(), qt.palette()
    apply_look(qt)
    yield
    qt.setStyleSheet("")
    qt.setPalette(palette)
    qt.setStyle(style)


@pytest.fixture
def window(app):  # noqa: F811
    app._window.setMinimumSize(1, 1)
    return app._window


def test_every_screen_and_tab(app, window):  # noqa: F811
    for screen in window.screens:
        window.open_screen(screen)
        assert_reachable(window, screen.title)
    for title in ("Settings", "Live"):
        window.open_screen(next(each for each in window.screens if each.title == title))
        pages = page(app, title)._pages
        for place in range(pages.count()):
            pages.show_page(pages.widget(place))
            assert_reachable(window, f"{title}, tab {place}")


def test_every_step_of_a_video(app, window):  # noqa: F811
    app._services.videos.create("clip")
    videos = page(app, "Videos")
    window.open_screen(window.screens[0])
    videos._open("clip")
    for name, tab in videos._video._named.items():
        videos._video.show_tab(tab)
        assert_reachable(window, name)


def test_every_step_of_a_video_with_several_characters(app, window, tmp_path):  # noqa: F811
    person = write_person(tmp_path / "ada.glb", Person())
    names = ("Ada", "Ben", "Bartholomew Maximilian of the Seven Northern Mountains")
    ids = [app._services.characters.add_model(person, name).id for name in names]
    app._services.layered.create("many", ids)
    videos = page(app, "Videos")
    window.open_screen(window.screens[0])
    videos._open("many")
    for name, tab in videos._layered._named.items():
        videos._layered.show_tab(tab)
        assert_reachable(window, f"Layers, {name}")
    script = videos._layered._named["Script"]
    videos._layered.show_tab(script)
    script._ways.picked.emit("apart")
    assert_reachable(window, "Layers, a script for each")


def test_live_while_it_runs(app, live, window):  # noqa: F811
    window.open_screen(next(each for each in window.screens if each.title == "Live"))
    live.start("ada")
    screen = page(app, "Live")
    screen._remote.watch()
    until = time.monotonic() + 5
    while not screen._is_running and time.monotonic() < until:
        settle()
    assert screen._is_running
    assert_reachable(window, "Live, running")


def test_a_new_character_can_be_saved(app, window, tmp_path):  # noqa: F811
    file = tmp_path / "ada.glb"
    file.write_bytes(b"glTF")
    window.open_screen(next(each for each in window.screens if each.title == "Characters"))
    characters = page(app, "Characters")
    problems = [Finding("warning", "Something that takes a whole line to say " * 3)] * 6
    portrait = Image.new("RGBA", (300, 300))
    characters._check.show_character(NewCharacter(file, problems, portrait))
    characters._views.show_page(characters._check)
    assert characters._check._add.isVisible()
    assert_reachable(window, "Checking a new character")


def test_making_a_puppet(app, window):  # noqa: F811
    window.open_screen(next(each for each in window.screens if each.title == "Characters"))
    page(app, "Characters").make_puppet()
    puppets = app._puppets
    for pages in (puppets._setup._pages, puppets._views):
        for place in range(pages.count()):
            pages.show_page(pages.widget(place))
            assert_reachable(window, f"Puppet, page {place}")


def test_the_first_start(app):  # noqa: F811
    app._replace_window(app._open_first_start)
    first = app._window
    first.setMinimumSize(1, 1)
    for step in range(first._steps.count()):
        first._show_step(step)
        assert_reachable(first, f"First start, step {step}")


def test_dialogs(window):
    def nothing(*_):
        return []

    long = Dialog("A question", window)
    for _ in range(12):
        long.content.addWidget(QLineEdit())
    long.add_action(QPushButton("Yes"))
    for dialog in (
        AddCharacterDialog(window, nothing, nothing, nothing),
        GuideDialog("Guide", PROGRAM_ROOT / CHARACTER_GUIDE, window),
        RestoreDialog("Deleted", nothing, nothing, window),
        long,
    ):
        dialog.show()
        assert_reachable(dialog, dialog.windowTitle(), resized=window)
        dialog.hide()


def test_a_window_takes_a_share_of_its_screen():
    QApplication.instance() or QApplication([])

    class Screen:
        def availableGeometry(self):
            return QRect(100, 0, 1000, 500 + TITLE_BAR)

    class Window(QWidget):
        def screen(self):
            return Screen()

    window = Window()
    fit_to_screen(window, share=0.8, smallest=0.5)
    assert window.geometry() == QRect(200, 50 + TITLE_BAR, 800, 400)
    assert window.minimumSize() == QSize(500, 250)


def test_a_hidden_page_never_stretches_the_one_in_sight():
    QApplication.instance() or QApplication([])
    pages, small, tall = PageStack(), QWidget(), QWidget()
    small.setMinimumSize(10, 20)
    tall.setMinimumSize(10, 2000)
    for one in (small, tall):
        pages.addWidget(one)
    assert pages.minimumSizeHint().height() == 20
    pages.show_page(tall)
    assert pages.minimumSizeHint().height() == 2000
