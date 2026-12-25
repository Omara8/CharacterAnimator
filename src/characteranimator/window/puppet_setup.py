"""Make a new 2D puppet: choose its pictures, say what each one shows, and build it."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLayout, QWidget

from characteranimator.app.characters import Character
from characteranimator.app.puppet_maker import PuppetMaker
from characteranimator.app.puppet_pictures import (
    PuppetPicture,
    obstacles,
    pictures_in,
    read_picture,
)
from characteranimator.window.background import Background
from characteranimator.window.drop_veil import DropVeil
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.fields import TextField
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.puppet_drop import (
    PictureInvitation,
    ask_folder,
    ask_pictures,
    pictures_and_folders,
)
from characteranimator.window.puppet_needs import PartsNeeded
from characteranimator.window.puppet_picture_list import PictureList
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words, row, text

BODIES = {"full": "Whole body", "upper": "Upper body only"}
SIDE_WIDTH = 328
NAMES_TIP = "Tip: names like body, head_closed, head_happy_wide or hand_fist_L are recognised."


class PuppetSetup(QWidget):
    made = Signal(Character)
    cancelled = Signal()
    stepped = Signal(int)  # 0: choosing pictures, 1: saying what they show
    _progress = Signal(int, int)  # sent by the worker, received on the window's own thread

    def __init__(self, maker: PuppetMaker, background: Background):
        super().__init__()
        self._maker = maker
        self._background = background
        self._body = "full"
        self._visit = 0  # which visit to this screen background work belongs to
        self._pictures = PictureList()
        self._pictures.changed.connect(self._review)
        self._needs = PartsNeeded()
        self._name = TextField("Name of the character")
        self._name.line.textChanged.connect(self._allow_making)
        self._bodies = Segmented(BODIES)
        self._bodies.picked.connect(self._pick_body)
        self._message = Banner("", Tone.BAD)
        self._bar = LinearProgress()
        self._bar_words = text("", "muted")
        self._work = QWidget()
        self._work.setLayout(column(self._bar_words, self._bar))
        self._progress.connect(self._show_progress)
        self._make = button("Make the puppet", self._start, Look.FILLED)
        self._cancel = button("Cancel", self.cancelled.emit, Look.TEXT)
        self._choosing, self._naming = self._choosing_page(), self._naming_page()
        self._pages = PageStack()
        self._pages.addWidget(self._choosing)
        self._pages.addWidget(self._naming)
        bottom = row(self._cancel, gap=24)
        bottom.addWidget(self._work, 1)
        bottom.addStretch()
        bottom.addWidget(self._make)
        layout = column(gap=16)
        layout.addWidget(self._pages, 1)
        layout.addWidget(self._message)
        layout.addLayout(bottom)
        self.setLayout(layout)
        self._veil = DropVeil(self, "Drop the pictures or their folder", pictures_and_folders)
        self._veil.dropped.connect(self.add_pictures)
        self.start()

    def start(self) -> None:
        """Begin with nothing chosen."""
        self._visit += 1
        self._body = "full"
        self._bodies.choose(self._body)
        self._name.set_text("")
        self._set_busy(False)
        self._pictures.clear()

    def add_pictures(self, places: list[Path]) -> None:
        known = self._pictures.files
        visit = self._visit

        def read() -> list[PuppetPicture]:
            return [read_picture(file) for file in pictures_in(places) if file not in known]

        def show(pictures: list[PuppetPicture]) -> None:
            if visit != self._visit:
                return
            self._set_busy(False)
            self._pictures.add(pictures)
            if not pictures:
                self._say("No new pictures were found there.", Tone.WARNING)

        if places:
            self._set_busy(True)
            self._bar_words.setText("Looking at the pictures…")
            self._bar.set_busy(True)
            self._background.run(read, show, lambda error: self._fail(visit, error))

    def _pick_body(self, body: str) -> None:
        self._body = body
        self._review()

    def _review(self) -> None:
        """Show what is there, what is missing, and whether the puppet can be made."""
        has_pictures = bool(self._pictures.rows)
        self._pages.show_page(self._naming if has_pictures else self._choosing)
        self._make.setVisible(has_pictures)
        self.stepped.emit(int(has_pictures))
        chosen = self._pictures.chosen
        self._needs.show_parts(chosen.values())
        problems = obstacles(chosen, self._body)
        if problems:
            self._say("\n".join(problems), Tone.WARNING)
        else:
            self._message.hide()
        self._allow_making()

    def _allow_making(self) -> None:
        chosen, name = self._pictures.chosen, self._name.text().strip()
        self._make.setEnabled(bool(chosen and name and not obstacles(chosen, self._body)))

    def _start(self) -> None:
        name, chosen, body = self._name.text().strip(), self._pictures.chosen, self._body
        visit = self._visit

        def done(character: Character) -> None:
            self._set_busy(False)
            self.made.emit(character)

        self._set_busy(True)
        self._show_progress(0, len(chosen))
        self._background.run(
            lambda: self._maker.make(name, chosen, body, self._progress.emit),
            done,
            lambda error: self._fail(visit, error),
        )

    def _show_progress(self, done: int, count: int) -> None:
        self._bar.set_fraction(done / count)
        self._bar_words.setText(f"Cutting out the pictures: {done} of {count}")

    def _fail(self, visit: int, error: Exception) -> None:
        if visit == self._visit:
            self._set_busy(False)
            self._review()
            self._say(error_words(error), Tone.BAD)

    def _set_busy(self, busy: bool) -> None:
        self.setAcceptDrops(not busy)
        self._pages.setEnabled(not busy)
        self._cancel.setEnabled(not busy)
        self._work.setVisible(busy)
        if busy:
            self._message.hide()
            self._make.setEnabled(False)  # otherwise the review decides

    def _say(self, words: str, tone: Tone) -> None:
        self._message.show_words(words, tone)
        self._message.show()

    def _choosing_page(self) -> QWidget:
        invitation = PictureInvitation()
        invitation.chosen.connect(self.add_pictures)
        left = column(gap=12)
        left.addWidget(invitation, 1)
        left.addWidget(text(NAMES_TIP, "muted", wrap=True))
        parts = column(text("Parts of a puppet", "heading"), PartsNeeded(), None, gap=16)
        return _with_side(left, parts)

    def _naming_page(self) -> QWidget:
        heading = row(
            text("What each picture shows", "heading"),
            None,
            button("Add a folder", lambda: self.add_pictures(ask_folder(self)), Look.TEXT),
            button("Add pictures", self._ask_more, Look.TONAL, Drawing.PLUS),
            gap=4,
        )
        left = column(gap=12)
        left.addLayout(heading)
        left.addWidget(ScrollArea(column(self._pictures, None)), 1)
        details = column(
            self._name,
            text("What the pictures show", "section"),
            self._bodies,
            text("Parts", "section"),
            self._needs,
            None,
            gap=12,
        )
        return _with_side(left, details)

    def _ask_more(self) -> None:
        self.add_pictures(ask_pictures(self))


def _with_side(left: QLayout, side: QLayout) -> QWidget:
    """A page with a card at its right side that scrolls by itself."""
    card = Card(column(ScrollArea(side)))
    card.setFixedWidth(SIDE_WIDTH)
    layout = row(gap=16)
    layout.addLayout(left, 1)
    layout.addWidget(card)
    page = QWidget()
    page.setLayout(layout)
    return page
