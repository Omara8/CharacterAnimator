"""When each line of a conversation is spoken, worked out from how long every line is.

Without a cue, a line starts when everybody before it has finished. A cue ties it to a line of
somebody else instead.
"""

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from graphlib import CycleError, TopologicalSorter

LEAD_S = 0.15  # before the first line
GAP_S = 0.3  # between one speaker and the next
TAIL_S = 0.5  # after the last line
CUT_IN_S = 0.3  # how long before the end of a line the one that cuts it off starts
FADE_S = 0.15  # how long a voice that is cut off takes to fall silent
LEAST_HEARD_S = 0.4  # of a line before it can be cut off; of a very short one, half


class Bond(Enum):
    """How a line is tied to a line of somebody else."""

    NONE = "none"
    CUTS_OFF = "cuts off"
    WAITS_FOR = "waits for"
    TOGETHER = "together with"


@dataclass(frozen=True)
class Turn:
    speaker: str
    bond: Bond = Bond.NONE
    partner: str = ""  # the speaker it is tied to
    pause: float | None = None  # seconds of silence that were asked for


@dataclass(frozen=True)
class Slot:
    """When a line is heard, in seconds from the start of the conversation."""

    start: float
    end: float
    fades_from: float | None = None  # where a voice that is cut off starts to fall silent


class Fault(Enum):
    """Why a cue cannot work."""

    SAYS_NOTHING = "the partner has no line at all"
    NOTHING_BEFORE = "the partner has no line before this one that could be cut off"
    ALREADY_OVER = "the line to cut off has ended, because another line waits for its end"
    CIRCLE = "the lines wait for each other"


@dataclass(frozen=True)
class Trouble:
    fault: Fault
    turns: tuple[int, ...] = ()  # every turn of a circle, in order


def find_troubles(turns: Sequence[Turn]) -> dict[int, Trouble]:
    """The turns whose cue cannot work, by their place in the conversation."""
    return _tie(turns)[1]


def schedule(turns: Sequence[Turn], lengths: Sequence[float]) -> list[Slot]:
    """When each turn is heard. A cue that cannot work counts as left out."""
    return _Clock(turns, lengths, _tie(turns)[0]).slots()


def total_seconds(slots: Sequence[Slot]) -> float:
    """The length that every track of the conversation has."""
    return max((slot.end for slot in slots), default=0.0) + TAIL_S


# --- which line a cue means -------------------------------------------------------------------

Links = list[int | None]  # for each turn, the one it is tied to


def _tie(turns: Sequence[Turn]) -> tuple[Links, dict[int, Trouble]]:
    links: Links = [None] * len(turns)
    troubles: dict[int, Trouble] = {}
    for index, turn in enumerate(turns):
        if turn.bond is Bond.NONE:
            continue
        links[index] = _partner_line(turns, index)
        if links[index] is None:
            troubles[index] = Trouble(_why_missing(turns, turn))
    _free_first_of_each_chorus(turns, links)
    for index, turn in enumerate(turns):
        if turn.bond is Bond.CUTS_OFF and _is_over(turns, links, index):
            troubles[index] = Trouble(Fault.ALREADY_OVER)
    for index in troubles:
        links[index] = None
    while circle := _circle(turns, links):
        for index in circle:
            links[index] = None
            troubles[index] = Trouble(Fault.CIRCLE, circle)
    return links, troubles


def _why_missing(turns: Sequence[Turn], turn: Turn) -> Fault:
    speaks = any(other.speaker == turn.partner for other in turns)
    return Fault.NOTHING_BEFORE if speaks else Fault.SAYS_NOTHING


def _partner_line(turns: Sequence[Turn], index: int) -> int | None:
    """The partner's last line before this one, or else the next one, which cannot be cut off.

    Lines that are spoken together often name each other, so there the ones that follow directly
    with the same cue come first.
    """
    turn = turns[index]
    if turn.bond is Bond.TOGETHER:
        for later in range(index + 1, len(turns)):
            if turns[later].bond is not Bond.TOGETHER:
                break
            if turns[later].speaker == turn.partner:
                return later
    before = (i for i in range(index - 1, -1, -1) if turns[i].speaker == turn.partner)
    after = (i for i in range(index + 1, len(turns)) if turns[i].speaker == turn.partner)
    found = next(before, None)
    return next(after, None) if found is None and turn.bond is not Bond.CUTS_OFF else found


def _free_first_of_each_chorus(turns: Sequence[Turn], links: Links) -> None:
    """Of lines that are all together with each other, the first one starts by itself."""
    for index in range(len(turns)):
        ring, place = [], index
        while place not in ring and turns[place].bond is Bond.TOGETHER and links[place] is not None:
            ring.append(place)
            place = links[place]
        if place in ring:
            links[min(ring[ring.index(place) :])] = None


def _is_over(turns: Sequence[Turn], links: Links, index: int) -> bool:
    """Whether a line between this one and the one it cuts off waits for the end of that one."""
    target = links[index]
    if target is None:
        return False

    def follows(turn: int | None, seen: tuple[int, ...] = ()) -> bool:
        if turn is None or turn <= target or turn in seen:
            return False
        link = links[turn]
        if link is None:
            return True
        waits = turns[turn].bond is Bond.WAITS_FOR
        return (waits and link == target) or follows(link, (*seen, turn))

    return any(follows(between) for between in range(target + 1, index))


# --- what has to be known first ---------------------------------------------------------------

START, END = "start", "end"
Moment = tuple[str, int]


def _reach(links: Links, index: int) -> int:
    """The last turn that a turn depends on through its cue and the cues of its partners."""
    seen: list[int] = []
    place: int | None = index
    while place is not None and place not in seen:
        seen.append(place)
        place = links[place]
    return max(seen)


def _earlier(links: Links, index: int) -> list[int]:
    """The turns before this one, without those that wait for something later."""
    return [i for i in range(index) if _reach(links, i) < index]


def _cutters(turns: Sequence[Turn], links: Links) -> dict[int, list[int]]:
    cutters = defaultdict(list)
    for index, link in enumerate(links):
        if link is not None and turns[index].bond is Bond.CUTS_OFF:
            cutters[link].append(index)
    return cutters


def _needs(turns: Sequence[Turn], links: Links) -> dict[Moment, set[Moment]]:
    """For each start and end, the ones that must be known before it."""
    cutters = _cutters(turns, links)
    needs: dict[Moment, set[Moment]] = {}
    for index, turn in enumerate(turns):
        link = links[index]
        waits_for = {
            (END, i)
            for i in _earlier(links, index)
            if link is None or turns[i].speaker == turn.speaker
        }
        if link is not None:
            waits_for.add((END if turn.bond is Bond.WAITS_FOR else START, link))
        needs[START, index] = waits_for
        needs[END, index] = {(START, index), *((START, i) for i in cutters[index])}
    return needs


def _circle(turns: Sequence[Turn], links: Links) -> tuple[int, ...]:
    """The turns with a cue in one circle of lines that wait for each other, if there is one."""
    try:
        TopologicalSorter(_needs(turns, links)).prepare()
    except CycleError as error:
        return tuple(sorted({index for _, index in error.args[1] if links[index] is not None}))
    return ()


class _Clock:
    """Works out the moments in an order in which each one only needs those before it."""

    def __init__(self, turns: Sequence[Turn], lengths: Sequence[float], links: Links):
        self._turns = turns
        self._lengths = lengths
        self._links = links
        self._cutters = _cutters(turns, links)
        self._starts: dict[int, float] = {}
        self._ends: dict[int, float] = {}

    def slots(self) -> list[Slot]:
        needs = _needs(self._turns, self._links)
        for kind, index in TopologicalSorter(needs).static_order():
            if kind == START:
                self._starts[index] = max(self._start(index), *self._own_ends(index), 0.0)
            else:
                self._ends[index] = min([self._full_end(index), *self._silenced(index)])
        return [self._slot(index) for index in range(len(self._turns))]

    def _slot(self, index: int) -> Slot:
        start, end = self._starts[index], self._ends[index]
        is_cut = end < self._full_end(index)
        return Slot(start, end, max(start, end - FADE_S) if is_cut else None)

    def _start(self, index: int) -> float:
        link, pause = self._links[index], self._turns[index].pause
        if link is None:
            ends = [self._ends[i] for i in _earlier(self._links, index)]
            usual = GAP_S if ends else LEAD_S
            return max(ends, default=0.0) + (usual if pause is None else pause)
        bond = self._turns[index].bond
        if bond is Bond.WAITS_FOR:
            return self._ends[link] + (GAP_S if pause is None else pause)
        if bond is Bond.TOGETHER:
            return self._starts[link] + (pause or 0.0)
        least_heard = min(LEAST_HEARD_S, self._lengths[link] / 2)
        return max(self._starts[link] + least_heard, self._full_end(link) - CUT_IN_S)

    def _own_ends(self, index: int) -> Iterator[float]:
        """Nobody says two lines at once."""
        speaker = self._turns[index].speaker
        return (
            self._ends[i] for i in _earlier(self._links, index) if self._turns[i].speaker == speaker
        )

    def _full_end(self, index: int) -> float:
        return self._starts[index] + self._lengths[index]

    def _silenced(self, index: int) -> list[float]:
        """When the voice is gone for each line that cuts this one off."""
        return [self._starts[i] + FADE_S for i in self._cutters[index]]
