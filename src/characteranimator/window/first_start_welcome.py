"""The first step of the first start: what the app does, and one button to begin."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QWidget

from characteranimator.window.logo import logo
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import words_label
from characteranimator.window.material.scheme import ON_SURFACE_VARIANT, Type
from characteranimator.window.widgets import button, column, text


class WelcomeStep(QWidget):
    start = Signal()
    skipped = Signal()  # to the main window at once

    def __init__(self):
        super().__init__()
        drawing = QLabel()
        drawing.setPixmap(logo(96))
        layout = column(None, drawing, gap=0)
        words = "Your voice goes in, and a video of your character saying it comes out."
        licence = (
            "Free, open source, works offline. "
            "Nothing is downloaded until you press the button for it."
        )
        for space, part in (
            (32, words_label("Welcome to CharacterAnimator", Type.DISPLAY)),
            (12, words_label(words, Type.BODY_LARGE, ON_SURFACE_VARIANT)),
            (32, button("Get started", self.start.emit, Look.FILLED)),
            (8, button("Set up later", self.skipped.emit, Look.TEXT)),
            (24, text(licence, "faint")),
        ):
            layout.addSpacing(space)
            layout.addWidget(part)
        layout.addStretch(1)
        for index in range(layout.count()):
            if part := layout.itemAt(index).widget():
                layout.setAlignment(part, Qt.AlignmentFlag.AlignHCenter)
        self.setLayout(layout)
