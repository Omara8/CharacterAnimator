"""What the app asks before it downloads something with a limit, or deletes something."""

from PySide6.QtWidgets import QWidget

from characteranimator.downloads.items import Item
from characteranimator.window.material import dialogs
from characteranimator.window.models_words import size_words


def agrees_to_limits(item: Item, parent: QWidget) -> bool:
    """True at once for an item whose licence limits nothing."""
    if not item.needs_agreement:
        return True
    return dialogs.ask(
        parent,
        f"{item.name} is not for videos that earn money",
        f"{item.licence}\n\nDo not use its voice in a video with adverts, sponsors or any other "
        "income. Only download it if you agree to this.",
        "I agree",
    )


def agrees_to_delete(item: Item, users: list[Item], parent: QWidget) -> bool:
    """`users` are the items that stop working without this one."""
    words = f"This frees up to {size_words(item.disk_bytes)}. You can download it again later."
    if users:
        names = " and ".join(user.name for user in users)
        words += f"\n\nWithout it, {names} cannot be used."
    if item.required:
        words += "\n\nWithout it, the app may not be able to make videos."
    return dialogs.ask(parent, f"Delete {item.name}?", words, "Delete", danger=True)
