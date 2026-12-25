"""What a live character can be asked for by hand: a few moves with a number key, and moods."""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QGridLayout, QWidget

from characteranimator.window.material.buttons import Look
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.widgets import button, column, text

# What the button says -> the move.
MOVES = {
    "Wave": "wave",
    "Shrug": "shrug",
    "Point at you": "point at you",
    "Thumbs up": "thumbs up",
    "Stop": "palm up, stop",
    "Facepalm": "facepalm",
    "Arms crossed": "arms crossed",
    "Big reveal": "big reveal",
    "Air quotes": "air quotes",
}
MOODS = ("calm", "happy", "smug", "surprised", "angry", "sad", "excited", "skeptical", "laugh")
ACROSS, MOODS_ACROSS = 3, 5


class LiveWishes(QWidget):
    move_wanted = Signal(str)
    mood_wanted = Signal(str)

    def __init__(self):
        super().__init__()
        moves = QWidget()
        grid = QGridLayout(moves)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        for across in range(ACROSS):
            grid.setColumnStretch(across, 1)
        for place, (words, move) in enumerate(MOVES.items()):
            key = str(place + 1)
            press = button(f"{key}  {words}", self._asking_for(move), Look.TONAL)
            grid.addWidget(press, place // ACROSS, place % ACROSS)
            QShortcut(QKeySequence(key), self, self._asking_for(move))
        self._mood = text("Mood", "heading")
        self._moods = Segmented({mood: mood.capitalize() for mood in MOODS}, MOODS_ACROSS)
        self._moods.picked.connect(self.mood_wanted)
        self.setLayout(
            column(
                text("Moves, with the keys 1 to 9", "heading"),
                moves,
                self._mood,
                self._moods,
                gap=12,
            )
        )

    def show_mood(self, mood: str) -> None:
        """Other programs can ask for moods that have no button here."""
        self._mood.setText(f"Mood: {mood}")
        self._moods.choose(mood if mood in MOODS else None)

    def _asking_for(self, move: str) -> Callable[[], None]:
        return lambda: self.move_wanted.emit(move)
