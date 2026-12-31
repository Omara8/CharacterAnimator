"""Asks for one move or mood, found by its picture or by a search."""

from collections.abc import Sequence

from PySide6.QtWidgets import QWidget

from characteranimator.performance.tags import Tag
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.material.fields import SearchField
from characteranimator.window.tag_about import TagAbout
from characteranimator.window.tag_card import TagCard
from characteranimator.window.tag_shelf import TagShelf
from characteranimator.window.widgets import button, column

SHARE, WIDEST = 0.85, 760


class TagPicker(Dialog):
    def __init__(self, title: str, parent: QWidget, tags: Sequence[Tag], own: Sequence[Tag] = ()):
        """`own` come from the files of the user's characters, and are shown first."""
        super().__init__(title, parent)
        self.picked: Tag | None = None
        self._about = TagAbout("Press a picture to choose it.")
        shelf = TagShelf(tags, self._make_card)
        shelf.offer_more(own)
        search = SearchField("Search")
        search.changed.connect(shelf.search)
        content = QWidget()
        layout = column(search, shelf, self._about)
        layout.setStretch(1, 1)
        content.setLayout(layout)
        self.fill_with(content, SHARE, WIDEST)
        self.add_action(button("Cancel", self.reject, Look.TEXT))

    def _make_card(self, tag: Tag) -> TagCard:
        card = TagCard(tag)
        card.clicked.connect(lambda _checked: self._pick(tag))
        self._about.follow(card)
        return card

    def _pick(self, tag: Tag) -> None:
        self.picked = tag
        self.accept()


def pick_tag(
    parent: QWidget, title: str, tags: Sequence[Tag], own: Sequence[Tag] = ()
) -> Tag | None:
    """None when the user changed their mind."""
    picker = TagPicker(title, parent, tags, own)
    picker.exec()
    picker.deleteLater()
    return picker.picked
