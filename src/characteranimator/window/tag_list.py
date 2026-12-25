"""The collection of moods and moves beside the script."""

from collections.abc import Callable, Sequence

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QWidget

from characteranimator.performance.tags import Tag, direction_tags, usable_tags
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.fields import SearchField
from characteranimator.window.material.menu import Menu
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.tag_about import TagAbout
from characteranimator.window.tag_card import TagCard
from characteranimator.window.tag_shelf import TagShelf
from characteranimator.window.widgets import button, column, row, text

WIDTH = 328
KINDS = {"mood": "Moods", "move": "Moves"}
OTHER = {"mood": "move", "move": "mood"}
HOW_TO = "Press a picture to add its tag to the script."


class TagList(Card):
    """A press on a card hands its tag to `insert`."""

    def __init__(self, insert: Callable[[str], object]):
        self._insert = insert
        tags = [*direction_tags(), *usable_tags()]
        self._about = TagAbout(HOW_TO)
        self._shelves = {
            kind: TagShelf([tag for tag in tags if tag.kind == kind], self._make_card)
            for kind in KINDS
        }
        self._kinds = Segmented(KINDS)
        self._kinds.picked.connect(self._open)
        self._groups = button("Groups", self._offer_groups, Look.TEXT, Drawing.DOWN)
        self._groups.setToolTip("Go to a group")
        self._search = SearchField("Search moods and moves")
        self._search.changed.connect(self._find)
        self._nothing = text("", "muted", wrap=True)
        self._show_other = button("", self._open_other, Look.TONAL)
        words = column(self._nothing, self._show_other, None, gap=12)
        words.setAlignment(self._show_other, Qt.AlignmentFlag.AlignLeft)
        words.setContentsMargins(4, 12, 4, 0)
        self._none = QWidget()
        self._none.setLayout(words)
        self._pages = PageStack(scheme.SURFACE_CONTAINER_LOW)
        for page in (*self._shelves.values(), self._none):
            self._pages.addWidget(page)
        layout = column(gap=8)
        layout.addLayout(row(self._kinds, None, self._groups, gap=0))
        layout.addWidget(self._search)
        layout.addWidget(self._pages, 1)
        layout.addWidget(self._about)
        super().__init__(layout)
        layout.setContentsMargins(12, 12, 12, 8)
        self.setFixedWidth(WIDTH)
        self._open("mood")

    def offer_more(self, tags: Sequence[Tag]) -> None:
        """The cameras, and the animations in the file of the video's character."""
        self._shelves["move"].offer_more(tags)
        self._show_found()

    def _make_card(self, tag: Tag) -> TagCard:
        card = TagCard(tag)
        card.clicked.connect(lambda _checked: self._use(tag))
        self._about.follow(card)
        return card

    def _use(self, tag: Tag) -> None:
        self._shelves[tag.kind].remember(tag)
        self._insert(tag.name)

    def _open(self, kind: str) -> None:
        self._kind = kind
        self._kinds.choose(kind)
        self._show_found()

    def _open_other(self) -> None:
        self._open(OTHER[self._kind])

    def _find(self, words: str) -> None:
        for shelf in self._shelves.values():
            shelf.search(words)
        self._show_found()

    def _show_found(self) -> None:
        """The cards that fit, or where else to look when this side has none."""
        shelf, other = self._shelves[self._kind], OTHER[self._kind]
        self._groups.setEnabled(bool(shelf.shown))
        if shelf.shown:
            self._pages.show_page(shelf)
            return
        elsewhere = len(self._shelves[other].shown)
        self._show_other.setVisible(bool(elsewhere))
        self._show_other.setText(f"Show {_count(elsewhere, other)}")
        this = self._kind if elsewhere else "mood or move"
        self._nothing.setText(f"No {this} fits this search.")
        self._pages.show_page(self._none)

    def _offer_groups(self) -> None:
        shelf = self._shelves[self._kind]
        menu = Menu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        for name in shelf.group_names:
            menu.add(name, None, lambda name=name: shelf.go_to(name))
        menu.popup(self._groups.mapToGlobal(QPoint(0, self._groups.height())))


def _count(number: int, kind: str) -> str:
    return f"1 {kind}" if number == 1 else f"{number} {kind}s"
