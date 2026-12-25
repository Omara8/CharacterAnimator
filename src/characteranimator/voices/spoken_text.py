"""Writes numbers and short forms out in words, because voice models misread digits."""

import re

from characteranimator.transcribing.spoken_forms import CURRENCIES, MAGNITUDES, spoken_forms

ENGLISH = "english"
NUMBER = r"(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*|0)(?:\.\d+)?"
# Only what is surely a plain number. The model itself reads times, dates, telephone numbers,
# "100m", which may be metres, and names such as "GPT-4".
NUMBER_ONLY = re.compile(
    rf"(?!\d{{3}}-\d{{4}}$)"
    rf"(?:[$£€¥]{NUMBER}(?:k|m|bn|b)?|{NUMBER}(?:%|st|nd|rd|th)?)"
    rf"(?:[-–—][$£€¥]?{NUMBER}%?)?",
    re.IGNORECASE,
)
PRICE = re.compile(r"([$£€])(\d[\d,]*)\.(\d\d)")
SMALL_COINS = {"$": "cents", "£": "pence", "€": "cents"}
ONE_OF = {
    "dollars": "dollar",
    "pounds": "pound",
    "euros": "euro",
    "cents": "cent",
    "pence": "penny",
}
EDGES = re.compile(r"^([\"'“‘(\[]*)(.*?)([\"'”’)\].,;:!?…]*)$", re.DOTALL)
SHORT_FORMS = {
    "Dr": "Doctor",
    "Mr": "Mister",
    "Mrs": "Missus",
    "Prof": "Professor",
    "vs": "versus",
    "etc": "et cetera",
}


def spoken_text(text: str, language: str) -> str:
    """`text` as it is said. Only English is changed; the model reads other languages itself."""
    if language.casefold() != ENGLISH:
        return text
    written = text.split()
    forms = spoken_forms(written)
    said = [
        _spoken(word, form, before, after)
        for word, form, before, after in zip(
            written, forms, ["", *written[:-1]], [*written[1:], ""], strict=True
        )
    ]
    if said and written[-1].endswith("etc."):
        said[-1] += "."  # this full stop also ended the sentence
    return " ".join(said)


def _spoken(word: str, form: list[str], before: str, after: str) -> str:
    start, core, end = EDGES.match(word).groups()
    if core in SHORT_FORMS and end.startswith("."):
        return f"{start}{SHORT_FORMS[core]}{end[1:]}"
    price = PRICE.fullmatch(core)
    if price and not _is_magnitude(after):
        return f"{start}{_price(*price.groups())}{end}"
    says_currency = _is_magnitude(core) and before[:1] in CURRENCIES
    if NUMBER_ONLY.fullmatch(core) or says_currency:
        if form[:1] == ["one"] and len(form) == 2:
            form = ["one", ONE_OF.get(form[1], form[1])]
        return f"{start}{' '.join(form)}{end}"
    return word


def _is_magnitude(word: str) -> bool:
    return EDGES.match(word)[2].casefold() in MAGNITUDES


def _price(currency: str, whole: str, coins: str) -> str:
    """ "$1.50" is said "one dollar and fifty cents"."""
    parts = [
        _amount(whole, CURRENCIES[currency]) if int(whole.replace(",", "")) else "",
        _amount(str(int(coins)), SMALL_COINS[currency]) if int(coins) else "",
    ]
    said = " and ".join(part for part in parts if part)
    return said or _amount("0", CURRENCIES[currency])


def _amount(number: str, unit: str) -> str:
    plain = number.replace(",", "")
    return f"{' '.join(spoken_forms([number])[0])} {ONE_OF[unit] if plain == '1' else unit}"
