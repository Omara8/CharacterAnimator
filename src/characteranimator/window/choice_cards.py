"""Cards with a picture to choose from, of which one is chosen."""

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.card import ClickCard, colour_words, words_label
from characteranimator.window.material.painting import css
from characteranimator.window.material.scheme import Type
from characteranimator.window.widgets import row

MARGIN = 12
GAP = 12
TICK = 18
FADED = css(scheme.ON_SURFACE, scheme.DISABLED_CONTENT)


class ChoiceCard(ClickCard):
    """A picture, a title and a line about it. The chosen one also has a tick."""

    def __init__(self, image: QWidget, title: str, note: str):
        layout = QVBoxLayout()
        super().__init__(layout, "elevated")
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(4)
        self._title = words_label(title, Type.LABEL, wrap=True)
        self._note = words_label(note, Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT, wrap=True)
        self._note.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._about = note
        self._tick = QLabel()
        self._tick.setFixedSize(TICK, TICK)
        self._sign = picture(Drawing.TICK_RING, scheme.PRIMARY, TICK)
        titled = row(gap=4)
        titled.addWidget(self._title, 1)
        titled.addWidget(self._tick, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(image)
        layout.addSpacing(4)
        layout.addLayout(titled)
        layout.addWidget(self._note, 1)
        self.setAccessibleName(title)
        self.set_chosen(False)

    def set_chosen(self, chosen: bool) -> None:
        super().set_chosen(chosen)
        if chosen:
            self._tick.setPixmap(self._sign)
        else:
            self._tick.clear()
        self.setAccessibleDescription(f"{self._about} Chosen." if chosen else self._about)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            on = self.isEnabled()
            colour_words(self._title, Type.LABEL, scheme.ON_SURFACE if on else FADED)
            colour_words(self._note, Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT if on else FADED)


class ChoiceCards(QWidget):
    """As many cards on a line as fit, all equally wide."""

    picked = Signal(str)

    def __init__(self, narrowest: int, widest: int):
        super().__init__()
        self._narrowest, self._widest = narrowest, widest
        self._cards: dict[str, ChoiceCard] = {}
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def offer(self, cards: dict[str, ChoiceCard]) -> None:
        """Replace all cards. Each one stands for a value."""
        for old in self._cards.values():
            old.hide()
            old.deleteLater()
        self._cards = cards
        for value, card in cards.items():
            card.setParent(self)
            card.pressed.connect(lambda value=value: self.picked.emit(value))
            card.show()
        self._place_cards()
        self.updateGeometry()

    def choose(self, chosen: str | None) -> None:
        """Show a value as chosen, without telling anyone."""
        for value, card in self._cards.items():
            if card.is_chosen != (value == chosen):
                card.set_chosen(value == chosen)

    def heightForWidth(self, width: int) -> int:
        heights = self._line_heights(width)
        return sum(heights) + GAP * max(len(heights) - 1, 0)

    def sizeHint(self) -> QSize:
        width = max(len(self._cards), 1) * (self._narrowest + GAP) - GAP
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        return QSize(self._narrowest, 0)

    def resizeEvent(self, _event: QResizeEvent) -> None:
        self._place_cards()

    def _place_cards(self) -> None:
        across, wide = self._columns(self.width())
        heights = self._line_heights(self.width())
        for place, card in enumerate(self._cards.values()):
            line, column = divmod(place, across)
            top = sum(heights[:line]) + line * GAP
            card.setGeometry(column * (wide + GAP), top, wide, heights[line])

    def _columns(self, width: int) -> tuple[int, int]:
        """How many cards stand on a line, and how wide each one is."""
        fitting = (width + GAP) // (self._narrowest + GAP)
        across = max(1, min(fitting, len(self._cards)))
        return across, min((width + GAP) // across - GAP, self._widest)

    def _line_heights(self, width: int) -> list[int]:
        across, wide = self._columns(width)
        heights = [card.heightForWidth(wide) for card in self._cards.values()]
        return [max(heights[start : start + across]) for start in range(0, len(heights), across)]
