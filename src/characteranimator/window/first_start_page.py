"""What every step of the first start after the welcome looks like."""

from PySide6.QtWidgets import QLabel, QLayout, QWidget

from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.widgets import column, row


def step_page(title: QLabel, note: QLabel, body: QLayout, actions: QLayout, width: int) -> QLayout:
    """A title, a body that scrolls when it has to, and the actions always in sight below it."""
    content = QWidget()
    content.setMaximumWidth(width)
    layout = column(title, note, gap=4)
    layout.addSpacing(16)
    layout.addWidget(ScrollArea(body), 1)
    layout.addSpacing(16)
    actions.setContentsMargins(0, 0, 8, 0)  # ends where the body ends, beside its scroll bar
    layout.addLayout(actions)
    content.setLayout(layout)
    page = row(None, content, None)
    page.setStretch(1, 100)
    page.setContentsMargins(24, 24, 24, 24)
    return page
