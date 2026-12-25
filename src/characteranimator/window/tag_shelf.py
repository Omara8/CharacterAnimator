"""All cards of one kind, moods or moves, under the headings of their groups."""

from collections.abc import Callable, Sequence

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.performance.tags import CAMERAS_GROUP, OWN_GROUP, Tag
from characteranimator.window.card_grid import CardGrid
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.tag_card import SIZES, TagCard
from characteranimator.window.widgets import column, text

GAP = 8
LATELY = "Used lately"
MOST_LATELY = {"mood": 3, "move": 2}  # one line of cards


class TagShelf(ScrollArea):
    def __init__(self, tags: Sequence[Tag], make_card: Callable[[Tag], TagCard]):
        self._make_card = make_card
        self._kind = tags[0].kind
        self._words = ""
        self._used: list[Tag] = []
        groups: dict[str, list[Tag]] = {}
        for tag in tags:
            groups.setdefault(tag.group, []).append(tag)
        self._lately = _Group(LATELY, self._kind)
        self._more = [_Group(name, self._kind) for name in (CAMERAS_GROUP, OWN_GROUP)]
        usual = [_Group(name, self._kind) for name in groups]
        self._groups = [*self._more, *usual]
        entries = column(self._lately, *self._groups, gap=0)
        entries.addStretch(1)
        super().__init__(entries)
        # Only now: a card without a place in the window would open as a window of its own.
        for group, members in zip(usual, groups.values(), strict=True):
            group.add([make_card(tag) for tag in members])
        self._show_lately()

    @property
    def group_names(self) -> list[str]:
        """The groups that have something to show now."""
        return [group.name for group in (self._lately, *self._groups) if not group.isHidden()]

    @property
    def shown(self) -> list[TagCard]:
        """The cards that fit the search."""
        return [card for group in self._groups for card in group.shown]

    def search(self, words: str) -> None:
        """Show only the tags that have all these words in their name or description."""
        self._words = words
        wanted = words.lower().split()
        for group in self._groups:
            group.show_only(lambda tag: _fits(tag, wanted))
        self._show_lately()
        self.verticalScrollBar().setValue(0)

    def offer_more(self, tags: Sequence[Tag]) -> None:
        """What only this user or this character has, above everything else."""
        for group in self._more:
            members = [tag for tag in tags if tag.group == group.name]
            before = [card.tag for card in group.cards]
            if members != before:
                self._used = [t for t in self._used if t not in before or t in members]
                group.clear()
                group.add([self._make_card(tag) for tag in members])
        self.search(self._words)

    def remember(self, tag: Tag) -> None:
        """Shown the next time the shelf is opened: now it would push the cards away."""
        others = [each for each in self._used if each != tag]
        self._used = [tag, *others][: MOST_LATELY[self._kind]]

    def go_to(self, name: str) -> None:
        group = next(each for each in (self._lately, *self._groups) if each.name == name)
        self.verticalScrollBar().glide_to(group.y())

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._show_lately()

    def _show_lately(self) -> None:
        """A search looks through everything, so there it would only repeat."""
        known = [card.tag for card in self._lately.cards]
        self._lately.add([self._make_card(tag) for tag in self._used if tag not in known])
        self._lately.show_in_order([] if self._words.strip() else self._used)


class _Group(QWidget):
    def __init__(self, name: str, kind: str):
        super().__init__()
        self.name = name
        self.cards: list[TagCard] = []
        self.shown: list[TagCard] = []
        self._grid = CardGrid(SIZES[kind].narrowest, GAP)
        layout = column(text(name, "section"), gap=GAP)
        layout.addLayout(self._grid)
        layout.setContentsMargins(0, 12, 0, 4)
        self.setLayout(layout)
        self.hide()  # until it has something to show

    def add(self, cards: list[TagCard]) -> None:
        self.cards += cards
        self._show([*self.shown, *cards])

    def clear(self) -> None:
        self._show([])
        for card in self.cards:
            card.deleteLater()
        self.cards = []

    def show_only(self, fits: Callable[[Tag], bool]) -> None:
        self._show([card for card in self.cards if fits(card.tag)])

    def show_in_order(self, tags: Sequence[Tag]) -> None:
        self._show([card for tag in tags for card in self.cards if card.tag == tag])

    def _show(self, cards: list[TagCard]) -> None:
        if cards != self.shown:
            self.shown = cards
            self._grid.set_cards(cards)
            for card in self.cards:
                card.setVisible(card in cards)
        self.setVisible(bool(cards))


def _fits(tag: Tag, wanted: Sequence[str]) -> bool:
    words = f"{tag.name} {tag.description}".lower()
    return all(word in words for word in wanted)
