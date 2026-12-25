"""How written words are said, so "$250 million" matches "two hundred and fifty million dollars"."""

import re
import string
from collections.abc import Sequence

NON_LETTERS = re.compile(r"[^\w]|_")
JOINERS = re.compile(r"[-–—/:]")
NUMBER_RANGE = re.compile(r"(?<=[\d%])[-–—](?=[$£€¥]?\d)")  # "25-50" is said "25 to 50"
EDGE_PUNCTUATION = re.sub(r"[$%]", "", string.punctuation) + "“”‘’«»…¿¡"
NUMBER = re.compile(
    r"(?P<currency>[$£€¥])?(?P<whole>\d{1,3}(?:,\d{3})+|\d+)(?:\.(?P<decimals>\d+))?"
    r"(?P<suffix>%|st|nd|rd|th|s|k|m|bn|b)?"
)

# fmt: off
ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen",
]
# fmt: on
TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
MAGNITUDES = {"trillion": 10**12, "billion": 10**9, "million": 10**6, "thousand": 10**3}
NUMBER_WORDS = {*ONES, *TENS, *MAGNITUDES, "hundred"}
LARGEST_NAMED = 10**15

CURRENCIES = {"$": "dollars", "£": "pounds", "€": "euros", "¥": "yen"}
PER_CENT = ["per", "cent"]
SUFFIX_WORDS = {
    "%": PER_CENT,
    "k": ["thousand"],
    "m": ["million"],
    "b": ["billion"],
    "bn": ["billion"],
}
ORDINAL_SUFFIXES = {"st", "nd", "rd", "th"}
IRREGULAR_ORDINALS = {
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}


def normalize(text: str) -> str:
    """Lower case, with everything except letters and digits removed."""
    return NON_LETTERS.sub("", text.lower())


def spoken_forms(words: Sequence[str]) -> list[list[str]]:
    """For each written word, the plain words it is said as. Empty for a lone dash and the like.

    A currency is said after the size that follows it: "$5 million" is "five", "million dollars".
    """
    forms: list[list[str]] = []
    currency: list[str] = []
    for word in words:
        form, next_currency = _spoken_form(word)
        if currency:
            holder = form if form and form[0] in MAGNITUDES else forms[-1]
            holder.extend(currency)
        forms.append(form)
        currency = next_currency
    if currency:
        forms[-1].extend(currency)
    return forms


def _spoken_form(word: str) -> tuple[list[str], list[str]]:
    """The spoken words, and the currency still to be said after them."""
    parts = [
        part.strip(EDGE_PUNCTUATION)
        for part in JOINERS.split(NUMBER_RANGE.sub("-to-", word.lower()))
    ]
    numbers = [NUMBER.fullmatch(part) for part in parts]
    if not any(numbers) and NUMBER_WORDS.isdisjoint(parts):
        return _plain_form(word), []
    form: list[str] = []
    currency: list[str] = []
    for part, number in zip(parts, numbers, strict=True):
        if number is None:
            form.extend(_plain_form(part))
            continue
        form.extend(_say_number(number))
        if number["currency"]:
            currency = [CURRENCIES[number["currency"]]]
    return form, currency


def _plain_form(text: str) -> list[str]:
    letters = normalize(text)
    if letters == "percent" or text.strip(EDGE_PUNCTUATION) == "%":
        return list(PER_CENT)
    return [letters] if letters else []


def _say_number(number: re.Match[str]) -> list[str]:
    whole, decimals, suffix = number["whole"], number["decimals"], number["suffix"]
    if decimals:
        words = [*_cardinal(int(whole.replace(",", ""))), "point", *_digits(decimals)]
    elif _is_year(whole):
        words = _year(int(whole))
    else:
        words = _cardinal(int(whole.replace(",", "")))
    if suffix in ORDINAL_SUFFIXES:
        return [*words[:-1], _ordinal(words[-1])]
    return [*words, *SUFFIX_WORDS.get(suffix, [])]


def _digits(text: str) -> list[str]:
    return [ONES[int(digit)] for digit in text]


def _is_year(whole: str) -> bool:
    return len(whole) == 4 and (1100 <= int(whole) < 2000 or 2010 <= int(whole) < 2100)


def _year(year: int) -> list[str]:
    century, rest = divmod(year, 100)
    if rest == 0:
        return [*_cardinal(century), "hundred"]
    return [*_cardinal(century), *(["oh"] if rest < 10 else []), *_cardinal(rest)]


def _cardinal(number: int) -> list[str]:
    if number >= LARGEST_NAMED:
        return _digits(str(number))
    words: list[str] = []
    for name, size in MAGNITUDES.items():
        if number >= size:
            words += [*_below_thousand(number // size), name]
            number %= size
    if words and 0 < number < 100:
        words.append("and")
    if number or not words:
        words += _below_thousand(number)
    return words


def _below_thousand(number: int) -> list[str]:
    hundreds, rest = divmod(number, 100)
    words = [ONES[hundreds], "hundred"] if hundreds else []
    if hundreds and rest:
        words.append("and")
    if rest >= 20:
        tens, ones = divmod(rest, 10)
        words += [TENS[tens - 2], *([ONES[ones]] if ones else [])]
    elif rest or not hundreds:
        words.append(ONES[rest])
    return words


def _ordinal(word: str) -> str:
    if word in IRREGULAR_ORDINALS:
        return IRREGULAR_ORDINALS[word]
    return word[:-1] + "ieth" if word.endswith("y") else word + "th"
