# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""What the two checks against PseudonyMed share: PseudonyMed's recogniser with lexident's
rules in place of its own, and the reading of a difference between the two.

lexident has four rules of its own (``lexident/recognise.py`` says them in full):

1. **Every listed spelling is looked for.**  PseudonyMed keeps one form for the words of an
   entry in a class, the first it is given; lexident keeps a form for every spelling that
   matches other texts.  So lexident finds more places, and may find another place where
   PseudonyMed has one.
2. **A place has every class that counts there.**  PseudonyMed gives a place one class: of
   the entries that match its words, the first whose rule of context holds, and where one
   matches as written and another by its stem, which comes first changes from run to run.
   lexident gives every class whose rule holds at the place, in one mention.
3. **Every package and class answers for itself.**  PseudonyMed reads all its lists as one:
   from a word on the longest entry is the hit, and the next hit begins after it.  lexident
   reads the entries of every package and class on their own, so that a shorter entry of
   another class or package is found inside a longer one, and the first profession after a
   cue is counted within one package.  ``tag`` gives these mentions, which may overlap;
   ``candidates`` reads all as one and gives places that do not overlap.  The titles of all
   packages stand in one chain beside a person.
4. **A registry number is given once**, wherever it stands.  PseudonyMed's ``candidates``
   give a number twice where a EudraCT label stands before a number of the newer EU CT
   form, and none where an entry lies on it.

This module is imported by the scripts beside it after they have set PseudonyMed's data
folder to a temporary one.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from pseudonymed.detection import identifiers as pseudonymed

from lexident.types import ID, LOCATION_HOSPITAL, NAME_TITLE, OTHER, PROFESSION

TYPE = {pseudonymed.CATEGORY_HOSPITAL: LOCATION_HOSPITAL,
        pseudonymed.CATEGORY_PROFESSION: PROFESSION, pseudonymed.CATEGORY_STUDY: ID,
        pseudonymed.CATEGORY_TITLE: NAME_TITLE, pseudonymed.CATEGORY_OTHER: OTHER}
CUE_REACH = 300  # how far before a profession the rule of context looks
Span = tuple[int, int]
Place = tuple[int, int, tuple[str, ...]]  # start, end, and the types of the place by name
Places = list[Place]


@dataclass(frozen=True)
class _Several:
    """What PseudonyMed's recogniser with lexident's rules gives where its own gives one
    class: a span with every class that counts there.  ``category`` is the profession when
    it is among them, because PseudonyMed's loop asks for it to move the cue on."""

    start: int
    end: int
    category: str
    categories: tuple[str, ...]


class WithEverySpelling(pseudonymed.Recogniser):
    """PseudonyMed's recogniser with the first rule: two forms of one class are one form
    only when they match the very same texts."""

    def _form(self, form: str, category: str, exact: bool | None = None) -> int:
        original = tuple(pseudonymed._TOKEN.findall(form))
        if not original or len(original) > pseudonymed.MAX_WORDS:
            return 0
        normal = tuple(pseudonymed._norm(token) for token in original)
        if exact is None:
            exact = category in (pseudonymed.CATEGORY_TITLE, pseudonymed.CATEGORY_STUDY)
        closing = form[-1] if form[-1] in ".)" else ""
        spelling = original if exact else tuple(token[:1].isupper() for token in original)
        if (normal, category, exact, spelling, closing) in self._seen:
            return 0
        self._seen.add((normal, category, exact, spelling, closing))
        self.index.setdefault(normal[0], []).append(
            pseudonymed._Pattern(normal, original, category, exact, closing))
        return 1


class AllAsOne(WithEverySpelling):
    """PseudonyMed's recogniser with the first two rules, all lists read as one: what
    lexident's ``candidates`` give.  A place has every class that matches its words and
    passes its rule of context."""

    def _match_at(self, text: str, tokens: list[Any], i: int, title: bool,
                  profession_end: int) -> _Several | None:
        start = tokens[i].start()
        ending: dict[int, set[str]] = {}
        for end, pattern in self._starting_at(text, tokens, i):
            if (pattern.category == pseudonymed.CATEGORY_TITLE) == title:
                ending.setdefault(end, set()).add(pattern.category)
        for end in sorted(ending, reverse=True):
            counting = sorted(category for category in ending[end] if pseudonymed._in_context(
                category, text, start, end, profession_end))
            if counting:
                profession = pseudonymed.CATEGORY_PROFESSION
                return _Several(start, end, profession if profession in counting else counting[0],
                                tuple(counting))
        return None


class EachForItself:
    """PseudonyMed's recogniser once for every package and class, each with the first rule
    and none knowing of the others (the third rule): what lexident's ``tag`` gives.  What
    they find at the same words is one place with the types of all of them (the second
    rule); registry numbers are found on their own (the fourth)."""

    def __init__(self) -> None:
        self.groups: dict[tuple[str, str], WithEverySpelling] = {}

    def _of(self, package: str, category: str) -> WithEverySpelling:
        return self.groups.setdefault((package, category),
                                      WithEverySpelling(registry_numbers=False))

    def add(self, term: str, category: str, exact: bool | None = None, package: str = "") -> int:
        return int(self._of(package, category).add(term, category, exact))

    def add_place(self, town: str, package: str = "") -> int:
        return int(self._of(package, pseudonymed.CATEGORY_HOSPITAL).add_place(town))

    def places(self, text: str) -> Places:
        """The places of every package and class but the titles, and the registry numbers."""
        types: dict[Span, set[str]] = {}
        for (_package, category), recogniser in self.groups.items():
            if category != pseudonymed.CATEGORY_TITLE:
                for found in recogniser.candidates(text):
                    types.setdefault((found.start, found.end), set()).add(
                        TYPE.get(category, category))
        for span in numbers(text):
            types.setdefault(span, set()).add(ID)
        return [(start, end, tuple(sorted(found))) for (start, end), found in sorted(types.items())]

    def titles(self, text: str) -> list[Span]:
        """The places of the titles of every package; those of two packages may overlap."""
        return sorted({(found.start, found.end)
                       for (_package, category), recogniser in self.groups.items()
                       if category == pseudonymed.CATEGORY_TITLE
                       for found in recogniser.candidates(text, title=True)})


def numbers(text: str) -> list[Span]:
    """The registry numbers PseudonyMed's patterns find, one that two patterns find once."""
    spans = [(m.start(), m.end()) for m in pseudonymed._STUDY_ID.finditer(text)]
    spans += [(m.start(1), m.end(1)) for m in pseudonymed._EUDRACT.finditer(text)]
    kept: list[Span] = []
    for start, end in sorted(spans, key=lambda span: (span[0], -span[1])):
        if not kept or start >= kept[-1][1]:
            kept.append((start, end))
    return kept


def chains(text: str, titles: Sequence[Span], people: Iterable[Span]) -> list[Span]:
    """The chains of titles beside persons as lexident forms them of the titles of all
    packages: a title counts directly at a person or directly at a title that counts, on its
    far side, by PseudonyMed's own test of what "directly" is.  A chain that overlaps a
    person or a chain before it is left out."""
    persons = [(start, end) for start, end in people if end > start]
    found = []
    for start, end in persons:
        for before in (True, False):
            edges, counting, grew = {start if before else end}, set(), True
            while grew:
                grew = False
                for a, b in titles:
                    if (a, b) not in counting and any(
                            (b <= edge and pseudonymed._adjacent(text[b:edge])) if before
                            else (a >= edge and pseudonymed._adjacent(text[edge:a]))
                            for edge in edges):
                        counting.add((a, b))
                        edges.add(a if before else b)
                        grew = True
            if counting:
                found.append((min(a for a, _b in counting), max(b for _a, b in counting)))
    kept: list[Span] = []
    for start, end in sorted(found, key=lambda span: (span[0], -span[1])):
        if not any(start < b and end > a for a, b in [*persons, *kept]):
            kept.append((start, end))
    return kept


def together(places: Places, more: Iterable[Place]) -> Places:
    """Places with others added: what stands at the same words is one place."""
    types: dict[Span, set[str]] = {}
    for start, end, found in [*places, *more]:
        types.setdefault((start, end), set()).update(found)
    return [(start, end, tuple(sorted(found))) for (start, end), found in sorted(types.items())]


def given(recogniser: Any, text: str) -> tuple[Places, Places]:
    """The places and the titles the ``candidates`` of a recogniser of either library give
    on a text, each a start, an end and its types.  A registry number PseudonyMed gives
    twice counts once; with lexident's rules one that stands at a place is a type of it."""
    found = recogniser.candidates(text), recogniser.candidates(text, title=True)
    if not isinstance(recogniser, pseudonymed.Recogniser):
        hits, titles = ([(c.start, c.end, c.classes) for c in part] for part in found)
        return hits, titles
    hits, titles = ([(c.start, c.end, tuple(sorted(
        TYPE.get(category, category)
        for category in getattr(c, "categories", (c.category,))))) for c in part]
        for part in found)
    hits = [hit for n, hit in enumerate(hits)
            if not any(hit[0] < end and hit[1] > start for start, end, _types in hits[:n])]
    if isinstance(recogniser, AllAsOne):
        at = set(numbers(text))
        hits = [(start, end, tuple(sorted({*types, ID})) if (start, end) in at else types)
                for start, end, types in hits]
    return hits, titles


def tagged(mentions: Iterable[Any]) -> Places:
    """The mentions lexident's ``tag`` gives as places: start, end and types."""
    return [(m.start, m.end, tuple(sorted({a.cls for a in m.assignments}))) for m in mentions]


def overlapping(places: Places) -> int:
    """How many of these places overlap another of them."""
    return sum(any(start < b and end > a and (a, b) != (start, end) for a, b, _types in places)
               for start, end, _types_ in places)


def beside(theirs: Places, ours: Places, several_packages: bool = False,
           ) -> tuple[Places, Places, Places, Places]:
    """Reads what lexident gives against what PseudonyMed as it is gives (one type a place,
    places that do not overlap):

    - the places lexident gives beyond PseudonyMed's;
    - the places of PseudonyMed at which lexident gives more types than PseudonyMed's one;
    - the places of PseudonyMed that lexident does not give because they made way: a place
      of lexident with another span lies on them, or, for a profession, the professions
      before it are not the same for both: lexident gives one there that PseudonyMed does
      not give, or, where the professions come from ``several_packages``, PseudonyMed gives
      one there that the package of this one need not know (each package counts the first
      profession after a cue for itself, and a form of address that one package lists as a
      profession is a form of address to another);
    - the places of PseudonyMed that lexident does not give, or gives without PseudonyMed's
      type, and that did not make way: these are not explained by lexident's rules."""
    at = {(start, end): types for start, end, types in ours}
    spans = {(start, end) for start, end, _types in theirs}
    professions = {(start, end) for start, end, types in theirs if PROFESSION in types}
    beyond = [place for place in ours if place[:2] not in spans]
    more = [place for place in ours if place[:2] in spans and len(place[2]) > 1]
    way, unexplained = [], []
    for start, end, types in theirs:
        if set(types) <= set(at.get((start, end), ())):
            continue
        lies_on = any(start < b and end > a and (a, b) != (start, end) for a, b, _types in ours)
        cue_taken = PROFESSION in types and any(
            PROFESSION in others and (a, b) not in professions and start - CUE_REACH <= b <= start
            for a, b, others in ours)
        cue_apart = several_packages and PROFESSION in types and any(
            start - CUE_REACH <= b <= start for _a, b in professions - {(start, end)})
        (way if lies_on or cue_taken or cue_apart else unexplained).append((start, end, types))
    return beyond, more, way, unexplained
