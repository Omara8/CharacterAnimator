"""Every move there is, to be found by its picture or by a search, and played with a press."""

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal

from characteranimator.performance.tags import Tag, own_tags, usable_tags
from characteranimator.window.material import scheme
from characteranimator.window.material.card import Card
from characteranimator.window.material.fields import SearchField
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.tag_about import TagAbout
from characteranimator.window.tag_card import TagCard
from characteranimator.window.tag_shelf import TagShelf
from characteranimator.window.widgets import column, text

WIDTH = 328
HOW_TO = "Press a picture to play the move."


class LiveMoves(Card):
    move_wanted = Signal(str)

    def __init__(self):
        moves = [tag for tag in usable_tags() if tag.kind == "move"]
        self._about = TagAbout(HOW_TO)
        self._shelf = TagShelf(moves, self._make_card)
        search = SearchField("Search all moves")
        search.changed.connect(self._find)
        self._none = text("No move fits this search.", "muted", wrap=True)
        self._none.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._none.setContentsMargins(4, 12, 4, 0)
        self._pages = PageStack(scheme.SURFACE_CONTAINER_LOW)
        for page in (self._shelf, self._none):
            self._pages.addWidget(page)
        layout = column(search, self._pages, self._about)
        layout.setStretch(1, 1)
        super().__init__(layout)
        layout.setContentsMargins(12, 12, 12, 8)
        self.setFixedWidth(WIDTH)

    def offer_own(self, moves: Sequence[str]) -> None:
        """The animations in the file of the character on stage."""
        self._shelf.offer_more(own_tags(moves))

    def _make_card(self, tag: Tag) -> TagCard:
        card = TagCard(tag)
        card.clicked.connect(lambda _checked: self._use(tag))
        self._about.follow(card)
        return card

    def _use(self, tag: Tag) -> None:
        self._shelf.remember(tag)
        self.move_wanted.emit(tag.name)

    def _find(self, words: str) -> None:
        self._shelf.search(words)
        self._pages.show_page(self._shelf if self._shelf.shown else self._none)
