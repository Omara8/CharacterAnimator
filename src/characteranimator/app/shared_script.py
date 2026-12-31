"""One script for all layers of a video: `Name: words` lines, with cues that tie them together.

    Ada: [happy] You made it!
    Ben: The bus broke down, and then I had to walk the whole
    Ada: [cuts Ben off] Wait. Is that a duck?

A cue stands before the words it is about. One in the middle of a line starts a new part there. A
line without a name goes on with what the one above says. All other tags are left for the acting.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from characteranimator.app.errors import AppError
from characteranimator.app.turns import Bond, Fault, Trouble, Turn, find_troubles
from characteranimator.script import TAG, spoken_words, whole_tags

LONGEST_WAIT_S = 60
MOST_NAME_WORDS = 4  # before a colon; more than that is a sentence

COLON = r"[ \t]*[:：]"
TAGS_BEFORE = r"(?:[ \t]*\[[^\]\n]*\])*[ \t]*"
LEADING_TAGS = re.compile(TAGS_BEFORE)
TEXT_BEFORE_COLON = re.compile(rf"([^\[\]:：.,!?]+?){COLON}(?=\s|\[|$)")

WAIT = re.compile(r"waits?\s+(?:for\s+)?(\d+(?:[.,]\d+)?)\s*(?:s|secs?|seconds?)?", re.IGNORECASE)
BONDS = {
    Bond.CUTS_OFF: re.compile(r"cuts?\s+(.+?)\s+off", re.IGNORECASE),
    Bond.WAITS_FOR: re.compile(r"waits?\s+for\s+(.+)", re.IGNORECASE),
    Bond.TOGETHER: re.compile(r"together\s+with\s+(.+)", re.IGNORECASE),
}
UNFINISHED_CUE = re.compile(r"(?:cuts?|waits?|together)\s.+", re.IGNORECASE)
CUE_BEFORE_NAME = r"\[\s*(?:cuts?|waits?\s+for|together\s+with)\s+"

HOW_TO_WRITE_CUES = "Write [cuts Name off], [wait 1.5 s], [waits for Name] or [together with Name]"


@dataclass(frozen=True)
class CueTag:
    text: str  # as it goes into the script, with its brackets
    about: str


@dataclass(frozen=True)
class Line:
    """What one speaker says in one go. `turn` holds the speaker's layer and the cue."""

    number: int  # of the line in the script, from 1
    turn: Turn
    text: str  # the words with the tags for the acting, without cues
    problem: str = ""  # in plain words, without the line number

    @property
    def layer(self) -> str:
        """Empty when no layer has the name that was written."""
        return self.turn.speaker

    @property
    def has_cue(self) -> bool:
        return self.turn.bond is not Bond.NONE or self.turn.pause is not None


def read_lines(text: str, speakers: Mapping[str, str]) -> list[Line]:
    """Everything that is said, in order. `speakers` gives the name of each layer by its id.

    A script line with a cue in its middle becomes several lines with the same number.
    """
    lines = [line for said in _said(text, speakers) for line in _parts(said, speakers)]
    troubles = find_troubles([line.turn for line in lines])
    return [
        replace(line, problem=_trouble_words(troubles[index], lines, index, speakers))
        if index in troubles and not line.problem
        else line
        for index, line in enumerate(lines)
    ]


def refuse_problems(lines: Iterable[Line]) -> None:
    """Raise when a line cannot be used as it is written."""
    for line in lines:
        if line.problem:
            raise AppError(f"Line {line.number}: {line.problem}", "Correct it in the script")


def have_cues(lines: Iterable[Line]) -> bool:
    return any(line.has_cue for line in lines)


def script_of(lines: Iterable[Line], layer: str) -> str:
    """What one layer says, as a script of its own. A blank line makes a pause between lines."""
    return "\n\n".join(line.text for line in lines if line.layer == layer)


def cue_tags(name: str) -> list[CueTag]:
    """The cues to offer, for a line that has to do with `name`."""
    return [
        CueTag(f"[cuts {name} off]", f"Starts before {name} has finished, who then falls silent"),
        CueTag("[wait 1 s]", "Starts after a pause. Change the number as you like"),
        CueTag(f"[waits for {name}]", f"Starts when {name} has finished"),
        CueTag(f"[together with {name}]", f"Both talk at once: starts together with {name}"),
    ]


def is_cue(tag: str) -> bool:
    """Whether the text between two brackets is a cue, whoever it names."""
    text = tag.strip()
    return any(pattern.fullmatch(text) for pattern in (WAIT, *BONDS.values()))


def rename_speaker(text: str, name: str, new_name: str) -> str:
    """The script with another name for one speaker, before the lines and in the cues."""
    old = _pattern_of(name)
    before_lines = re.compile(rf"^({TAGS_BEFORE}){old}(?={COLON})", re.IGNORECASE | re.MULTILINE)
    in_cues = re.compile(rf"({CUE_BEFORE_NAME}){old}(?=\s*\]|\s+off\s*\])", re.IGNORECASE)
    for pattern in (before_lines, in_cues):
        text = pattern.sub(lambda found: f"{found[1]}{new_name}", text)
    return text


def cut_text(text: str, share: float) -> str:
    """The part of a line that is heard when its voice stops after a `share` of its length.

    How long a word takes is judged by its letters. The first word always stays.
    """
    pieces = re.findall(r"\[[^\]]*\]|[^\s\[]+", text)
    letters = [0 if piece.startswith("[") else len(piece) for piece in pieces]
    allowed, heard, kept = share * sum(letters), 0, 0
    for index, length in enumerate(letters):
        heard += length
        if length and (heard <= allowed or not kept):
            kept = index + 1
    return " ".join(pieces[:kept])


# --- who says what ----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Said:
    """One line of the script with those that go on with it."""

    number: int
    layer: str
    text: str
    problem: str = ""


def _said(text: str, speakers: Mapping[str, str]) -> list[_Said]:
    layers = {_plain(name): layer for layer, name in speakers.items()}
    found: list[_Said] = []
    for number, written in enumerate(whole_tags(text).splitlines(), start=1):
        if not written.strip():
            continue
        name, words = _split_name(written, speakers.values())
        if name:
            layer = layers.get(_plain(name), "")
            found.append(_Said(number, layer, words, "" if layer else _nobody(name)))
        elif found:
            found[-1] = replace(found[-1], text=f"{found[-1].text} {words}")
        else:
            found.append(_Said(number, "", words, "There is no name and colon before the words."))
    return found


def _split_name(written: str, names: Iterable[str]) -> tuple[str, str]:
    """The name before a line, or nothing, and the rest of the line."""
    tags = LEADING_TAGS.match(written).group()
    rest = written[len(tags) :]
    for name in sorted(names, key=len, reverse=True):
        if found := re.match(rf"{_pattern_of(name)}{COLON}", rest, re.IGNORECASE):
            return name, tags + rest[found.end() :]
    found = TEXT_BEFORE_COLON.match(rest)
    if found and _looks_like_name(found[1]):
        return found[1], tags + rest[found.end() :]
    return "", written


def _looks_like_name(text: str) -> bool:
    words = text.split()
    return len(words) == 1 or (len(words) <= MOST_NAME_WORDS and not words[0][0].islower())


def _nobody(name: str) -> str:
    return f"There is no layer called '{name}'. Add one, or correct the name."


def _pattern_of(name: str) -> str:
    return r"\s+".join(re.escape(word) for word in name.split())


def _plain(name: str) -> str:
    return " ".join(name.split()).casefold()


# --- cues -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Cue:
    text: str
    bond: Bond = Bond.NONE
    partner: str = ""
    pause: float | None = None
    problem: str = ""


@dataclass
class _Part:
    text: str = ""
    cues: list[_Cue] = field(default_factory=list)


def _parts(said: _Said, speakers: Mapping[str, str]) -> list[Line]:
    parts, position = [_Part()], 0
    for tag in TAG.finditer(said.text):
        parts[-1].text += said.text[position : tag.start()]
        position = tag.end()
        cue = _read_cue(tag.group(1).strip(), speakers)
        if cue is None:
            parts[-1].text += tag.group()
            continue
        if _has_words(parts[-1].text):
            parts.append(_Part())
        parts[-1].cues.append(cue)
    parts[-1].text += said.text[position:]
    return [_line(said, part) for part in parts]


def _line(said: _Said, part: _Part) -> Line:
    bond = next((cue for cue in part.cues if cue.bond is not Bond.NONE), _Cue(""))
    pause = next((cue.pause for cue in part.cues if cue.pause is not None), None)
    return Line(
        said.number,
        Turn(said.layer, bond.bond, bond.partner, pause),
        " ".join(part.text.split()),
        said.problem or _problem_of(said, part),
    )


def _problem_of(said: _Said, part: _Part) -> str:
    unclear = next((cue.problem for cue in part.cues if cue.problem), "")
    if unclear:
        return unclear
    if len(part.cues) > 1 and not _go_together(part.cues):
        named = " and ".join(f"[{cue.text}]" for cue in part.cues)
        return f"{named} do not work together. Keep one of them."
    if any(cue.partner == said.layer for cue in part.cues if cue.partner):
        return "A cue has to name somebody else, not the one who speaks."
    if not _has_words(part.text):
        return "There are no words to say here."
    return ""


def _go_together(cues: Sequence[_Cue]) -> bool:
    """One pause can go with one other cue, but a line that cuts in cannot also wait."""
    bonds = [cue.bond for cue in cues if cue.bond is not Bond.NONE]
    return len(cues) == 2 and len(bonds) == 1 and bonds[0] is not Bond.CUTS_OFF


def _read_cue(text: str, speakers: Mapping[str, str]) -> _Cue | None:
    """None for a tag that is not a cue."""
    if wait := WAIT.fullmatch(text):
        seconds = float(wait[1].replace(",", "."))
        too_long = f"[{text}] is too long. A pause can last up to {LONGEST_WAIT_S} seconds."
        return _Cue(text, pause=seconds, problem=too_long if seconds > LONGEST_WAIT_S else "")
    for bond, pattern in BONDS.items():
        if found := pattern.fullmatch(text):
            wanted = _plain(found[1])
            partner = next((i for i, name in speakers.items() if _plain(name) == wanted), "")
            return _Cue(text, bond, partner) if partner else _Cue(text, problem=_nobody(found[1]))
    if UNFINISHED_CUE.fullmatch(text):
        return _Cue(text, problem=f"[{text}] is not clear. {HOW_TO_WRITE_CUES}.")
    return None


def _has_words(text: str) -> bool:
    return any(character.isalnum() for word in spoken_words(text) for character in word)


# --- cues that cannot work --------------------------------------------------------------------


def _trouble_words(
    trouble: Trouble, lines: Sequence[Line], index: int, speakers: Mapping[str, str]
) -> str:
    partner = speakers.get(lines[index].turn.partner, "")
    match trouble.fault:
        case Fault.SAYS_NOTHING:
            return f"{partner} says nothing in this script."
        case Fault.NOTHING_BEFORE:
            return f"{partner} has not said anything before this line, so nobody can be cut off."
        case Fault.ALREADY_OVER:
            return (
                f"{partner} has already finished here, because somebody else speaks in between. "
                f"Put this line right after the one of {partner}."
            )
        case Fault.CIRCLE:
            return _circle_words(sorted({lines[i].number for i in trouble.turns}))


def _circle_words(numbers: list[int]) -> str:
    if len(numbers) == 1:
        return "This line waits for something that comes after it. Remove its cue."
    named = f"{', '.join(map(str, numbers[:-1]))} and {numbers[-1]}"
    return f"The lines {named} wait for each other, so none can start. Remove one of the cues."
