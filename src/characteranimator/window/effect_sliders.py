"""One slider for each thing a voice preset can change, with its value in plain words."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QWidget

from characteranimator.sound.effects import VoiceEffects
from characteranimator.window.material import scheme
from characteranimator.window.material.slider import GAP, THUMB, TRACK, Slider
from characteranimator.window.widgets import text

VALUE_WIDTH = 120  # room for the longest words, so that no slider changes its length


def pitch_words(semitones: float) -> str:
    if not semitones:
        return "Normal"
    return f"{semitones:+g} semitone{'' if abs(semitones) == 1 else 's'}"


def size_words(size: float) -> str:
    if not size:
        return "Normal"
    return f"{abs(size):.0%} {'larger' if size > 0 else 'smaller'}"


def loudness_words(decibels: float) -> str:
    return f"{decibels:+g} dB" if decibels else "Normal"


def strength_words(share: float) -> str:
    return f"{share:.0%}" if share else "Off"


@dataclass(frozen=True)
class Effect:
    field: str  # of VoiceEffects
    title: str
    most: float
    step: float
    words: Callable[[float], str]
    both_ways: bool = False  # from -most to most, with nothing changed in the middle


VOICE = (
    Effect("pitch", "Pitch", 12, 0.5, pitch_words, both_ways=True),
    Effect("size", "Size of the voice", 1, 0.05, size_words, both_ways=True),
    Effect("bass", "Bass", 12, 0.5, loudness_words, both_ways=True),
    Effect("treble", "Treble", 12, 0.5, loudness_words, both_ways=True),
)
EXTRAS = (
    Effect("gravel", "Gravel", 1, 0.01, strength_words),
    Effect("robot", "Robot", 1, 0.01, strength_words),
    Effect("radio", "Radio", 1, 0.01, strength_words),
    Effect("echo", "Echo", 1, 0.01, strength_words),
    Effect("room", "Room", 1, 0.01, strength_words),
    Effect("quiet_background", "Quiet the background", 1, 0.01, strength_words),
)


class EffectSlider(Slider):
    """Its positions are steps of the effect."""

    def __init__(self, effect: Effect):
        most = round(effect.most / effect.step)
        super().__init__(-most if effect.both_ways else 0, most)
        self._effect = effect
        self.setAccessibleName(effect.title)
        self.set_value_words(lambda position: effect.words(self._value_at(position)))

    @property
    def amount(self) -> float:
        return self._value_at(self.value())

    def show_amount(self, amount: float) -> None:
        """Move there without telling anyone."""
        with QSignalBlocker(self):
            self.setValue(round(amount / self._effect.step))
        self.update()

    def _value_at(self, position: int) -> float:
        return round(position * self._effect.step, 2)

    def _paint_track(self, painter: QPainter, middle: float, colour: QColor) -> None:
        """One that goes both ways is filled from its centre to the thumb."""
        if not self._effect.both_ways:
            super()._paint_track(painter, middle, colour)
            return
        super()._paint_track(painter, middle, QColor(scheme.SECONDARY_CONTAINER))
        centre, near = self.width() / 2, THUMB / 2 + GAP
        start, end = (centre, middle - near) if middle > centre else (middle + near, centre)
        if end > start:
            top = (self.height() - TRACK) / 2
            painter.fillRect(QRectF(start, top, end - start, TRACK), colour)


class EffectSliders(QWidget):
    tuned = Signal(object)  # the VoiceEffects as they are now, at every movement

    def __init__(self):
        super().__init__()
        self._effects = VoiceEffects()
        self._sliders: dict[Effect, EffectSlider] = {}
        self._words: dict[Effect, QLabel] = {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(0)
        grid.setColumnStretch(1, 1)
        for effect in VOICE:
            self._add(grid, effect)
        grid.addWidget(_line(), grid.rowCount(), 0, 1, 3)
        for effect in EXTRAS:
            self._add(grid, effect)
        self.show_effects(self._effects)

    def show_effects(self, effects: VoiceEffects) -> None:
        """Without telling anyone."""
        self._effects = effects
        for effect, slider in self._sliders.items():
            amount = getattr(effects, effect.field)
            slider.show_amount(amount)
            self._words[effect].setText(effect.words(amount))

    def _add(self, grid: QGridLayout, effect: Effect) -> None:
        slider, words = EffectSlider(effect), text("", "muted")
        words.setFixedWidth(VALUE_WIDTH)
        words.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        slider.valueChanged.connect(lambda _position: self._tune(effect))
        self._sliders[effect], self._words[effect] = slider, words
        line = grid.rowCount()
        for place, part in enumerate((text(effect.title, "name"), slider, words)):
            grid.addWidget(part, line, place)

    def _tune(self, effect: Effect) -> None:
        amount = self._sliders[effect].amount
        self._words[effect].setText(effect.words(amount))
        self._effects = self._effects.model_copy(update={effect.field: amount})
        self.tuned.emit(self._effects)


def _line() -> QFrame:
    """A thin line between two groups of sliders."""
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"QFrame {{ background: {scheme.OUTLINE_VARIANT}; border: 0; }}")
    return line
