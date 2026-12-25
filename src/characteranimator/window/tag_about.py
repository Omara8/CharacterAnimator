"""The words under a collection of tags: how to use it, or what the card looked at does."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from characteranimator.window.tag_card import TagCard
from characteranimator.window.tag_player import TagPlayer

HEIGHT = 36  # two lines


class TagAbout(QLabel):
    """Also plays the picture of the card that is looked at."""

    def __init__(self, how_to: str):
        super().__init__(how_to)
        self._how_to = how_to
        self._player = TagPlayer(self)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setProperty("role", "faint")
        self.setWordWrap(True)
        self.setFixedHeight(HEIGHT)
        self.setAlignment(Qt.AlignmentFlag.AlignTop)

    @property
    def is_playing(self) -> bool:
        return self._player.is_playing

    def follow(self, card: TagCard) -> None:
        card.noticed.connect(lambda here: self._notice(card, here))

    def _notice(self, card: TagCard, here: bool) -> None:
        self.setText(card.tag.description if here else self._how_to)
        if here:
            self._player.play(card)
        else:
            self._player.stop()
