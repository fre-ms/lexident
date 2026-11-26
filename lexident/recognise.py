# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Recognition: where does a text name a hospital, a profession, a study, a title?

The entries of the packages are indexed in the forms their class allows
(:mod:`lexident.forms`), a text is searched token by token for the longest entry, and a hit
counts only where the rule of context of its class holds (:mod:`lexident.context`).

- Upper and lower case do not matter, except that a word entered with a capital needs one in
  the text ("Klinikum halle" is no hospital), and umlauts may be written out.
- A German inflection ending is allowed on a word of four or more letters ("Klinikums").
- Titles, studies and what a package calls an abbreviation match in nothing but their
  registered spelling.
- The words of an entry may be separated by up to six characters of blanks and punctuation,
  not by an empty line.
- Of two entries of one class whose forms are the same words in another spelling, the first
  decides which spelling is looked for.
- Where entries of several classes match the same words, the class of the entry that lists
  the word as it stands comes before that of an entry found by its stem, and among those the
  entry taken in first.

The result is deterministic: the same text and the same entries in the same order give the
same hits.  These are the rules of PseudonyMed's identifier step, from which this module
comes.  A mention says more than a hit there did: the concepts behind it, all that list its
words (a better kind of match shutting out a worse one), and how the text spells them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from lexcor.recognise import Assignment, Kind, Mention
from lexcor.store import Entry, Store
from lexcor.words import SUFFIXES

from lexident.context import Span, beside, in_context, registry_numbers
from lexident.forms import MAX_WORDS, TOKEN, forms_for, norm, town_forms
from lexident.types import (
    HOSPITAL_TOWN,
    ID,
    LOCATION_HOSPITAL,
    NAME_TITLE,
    PROFESSION,
    REGISTERED_SPELLING,
)

_GAP = re.compile(r"[\s.,'’&/()+:–—-]{0,6}")
_RANK = {Kind.AS_WRITTEN: 0, Kind.VARIANT: 1, Kind.INFLECTED: 2}
# what a registry number found by its pattern is assigned: no concept of a package
REGISTRY_NUMBER = Assignment("", "", "registry-number", "", ID, Kind.AS_WRITTEN, "")
Token = re.Match[str]


@dataclass(frozen=True)
class _Listed:
    """An entry behind a form: the words of the form as this entry spells them."""

    original: tuple[str, ...]
    exact: bool
    entry: Entry


@dataclass
class _Pattern:
    """One indexed form: its words as typed and normalised, and the entries that list it.
    The first entry decides the spelling that is looked for."""

    normal: tuple[str, ...]
    original: tuple[str, ...]
    cls: str
    exact: bool  # the registered spelling only
    closing: str  # the full stop or bracket the form ends with ("Dr. med.", "Halle (Saale)")
    listed: list[_Listed] = field(default_factory=list)


@dataclass(frozen=True)
class Candidate:
    """A place in a text that entries of one class match, the rule of context passed:
    its span in code points, its type, and the concepts it may mean."""

    start: int
    end: int
    cls: str
    assignments: tuple[Assignment, ...] = ()


def _connected(text: str, before: Token, token: Token) -> bool:
    """Do two neighbouring tokens belong to one entry: at most six characters of blanks and
    punctuation between them, and no empty line?"""
    between = text[before.end():token.start()]
    return _GAP.fullmatch(between) is not None and "\n\n" not in between


def _matches(original: str, normal: str, token: str, exact: bool) -> bool:
    """Is a token one word of an entry: exactly, or normalised and with an inflection
    ending, keeping a capital where the entry has one?"""
    if exact:
        return token == original
    if original[:1].isupper() and not token[:1].isupper():
        return False
    word = norm(token)
    if word == normal:
        return True
    return len(normal) >= 4 and any(
        word.endswith(s) and word[:-len(s)] == normal for s in SUFFIXES)


def _kind(listed: _Listed, normal: tuple[str, ...], words: Sequence[str]) -> Kind | None:
    """How these words spell the form of an entry; None when the entry alone would not have
    matched them."""
    kind = Kind.AS_WRITTEN
    for original, form, word in zip(listed.original, normal, words, strict=True):
        if not _matches(original, form, word, listed.exact):
            return None
        if word.casefold() == original.casefold():
            continue
        if norm(word) != form:
            kind = Kind.INFLECTED
        elif kind is Kind.AS_WRITTEN:
            kind = Kind.VARIANT
    return kind


class Recogniser:
    """The entries of some packages with their matcher."""

    name = "lexident"

    def __init__(self, registry_numbers: bool = True) -> None:
        self.registry_numbers = registry_numbers  # NCT, DRKS and the like as hits of type ID
        self.index: dict[str, list[_Pattern]] = {}
        self.per_class: dict[str, int] = {}
        self._known: dict[tuple[tuple[str, ...], str], _Pattern] = {}

    @property
    def count(self) -> int:
        """How many entries the matcher took in, over all classes."""
        return sum(self.per_class.values())

    def add(self, term: str, cls: str, exact: bool | None = None,
            entry: Entry | None = None) -> int:
        """Take one entry in (a hospital with its short forms, a town that has a hospital
        with the names of its hospital); returns how many new forms it brought.  ``exact``
        asks for the registered spelling and nothing else (when None: titles and studies
        only).  ``entry`` is the concept a hit is assigned to; without it a hit says its
        class and the term."""
        term = " ".join(term.split())
        if cls == HOSPITAL_TOWN:
            return self.add_place(term, entry)
        if entry is None:
            entry = Entry(term, "", "", "", "", cls, "", "abbreviation" if exact else "synonym")
        new = sum(self._form(form, cls, exact, entry)
                  for form in sorted(forms_for(term, cls, exact)))
        if new:
            self.per_class[cls] = self.per_class.get(cls, 0) + 1
        return new

    def add_place(self, town: str, entry: Entry | None = None) -> int:
        """Take in the short names of a hospital for a town that has one: "Klinikum <town>",
        "Krankenhaus <town>" and the like, also without an addition in brackets ("Halle
        (Saale)"); returns how many new forms.  The town itself is never tagged."""
        if entry is None:
            entry = Entry(" ".join(town.split()), "", "", "", "", HOSPITAL_TOWN, "", "synonym")
        return sum(self._form(form, LOCATION_HOSPITAL, None, entry) for form in town_forms(town))

    def _form(self, form: str, cls: str, exact: bool | None, entry: Entry) -> int:
        """Index one form (1) unless it is empty or too long, or its words are known in this
        class already (0): then the entry is noted behind the form that is there."""
        original = tuple(TOKEN.findall(form))
        if not original or len(original) > MAX_WORDS:
            return 0
        normal = tuple(norm(t) for t in original)
        if exact is None:
            exact = cls in REGISTERED_SPELLING
        listed = _Listed(original, exact, entry)
        known = self._known.get((normal, cls))
        if known is not None:
            known.listed.append(listed)
            return 0
        pattern = _Pattern(normal, original, cls, exact, form[-1] if form[-1] in ".)" else "",
                           [listed])
        self._known[(normal, cls)] = pattern
        self.index.setdefault(normal[0], []).append(pattern)
        return 1

    # -- matching ----------------------------------------------------------------------------------
    def _starting_at(self, text: str, tokens: list[Token], i: int) -> list[tuple[int, _Pattern]]:
        """Every form that matches from token ``i`` on, with the place where it ends: the
        forms listed under the token as it stands first, then those under its stems."""
        word = norm(tokens[i].group())
        keys = [word, *(word[:-len(s)] for s in SUFFIXES
                        if word.endswith(s) and len(word) > len(s) + 3)]
        found: list[tuple[int, _Pattern]] = []
        for key in keys:
            for pattern in self.index.get(key, ()):
                end = self._end_of(text, tokens, i, pattern)
                if end is not None:
                    found.append((end, pattern))
        return found

    def _end_of(self, text: str, tokens: list[Token], i: int, pattern: _Pattern) -> int | None:
        """Where a form ends when its words match the tokens from ``i`` on, each joined to
        the one before; None otherwise."""
        if i + len(pattern.normal) > len(tokens):
            return None
        for k, (original, normal) in enumerate(zip(pattern.original, pattern.normal,
                                                   strict=True)):
            token = tokens[i + k]
            if k and not _connected(text, tokens[i + k - 1], token):
                return None
            if not _matches(original, normal, token.group(), pattern.exact):
                return None
        end = tokens[i + len(pattern.normal) - 1].end()
        if pattern.closing and text[end:end + 1] == pattern.closing:
            end += 1
        return end

    def _match_at(self, text: str, tokens: list[Token], i: int, title: bool,
                  boundary: int) -> Candidate | None:
        """The longest entry at token ``i`` of the wanted kind (titles, or the rest) that
        passes the rule of context of its class; None when none does."""
        start = tokens[i].start()
        found = sorted(self._starting_at(text, tokens, i), key=lambda hit: -hit[0])
        for end, pattern in found:
            if (pattern.cls == NAME_TITLE) == title \
                    and in_context(pattern.cls, text, start, end, boundary):
                same = [p for e, p in found if e == end and p.cls == pattern.cls]
                return Candidate(start, end, pattern.cls, _assignments(same, tokens, i))
        return None

    def candidates(self, text: str, title: bool = False) -> list[Candidate]:
        """The hits that pass the rule of context of their class, in reading order and
        without overlaps; registry numbers of studies among them.  With ``title`` the titles
        instead and nothing else: they count only beside a person (:func:`titles`)."""
        tokens = list(TOKEN.finditer(text))
        found: list[Candidate] = []
        boundary = 0  # where the last profession ended: the first one after a cue takes it
        i = 0
        while i < len(tokens):
            chosen = self._match_at(text, tokens, i, title, boundary)
            if chosen is None:
                i += 1
                continue
            found.append(chosen)
            if chosen.cls == PROFESSION:
                boundary = chosen.end
            while i < len(tokens) and tokens[i].start() < chosen.end:
                i += 1
        if not title and self.registry_numbers:
            found += [Candidate(start, end, ID, (REGISTRY_NUMBER,))
                      for start, end in registry_numbers(text)
                      if not any(start < c.end and end > c.start for c in found)]
            found.sort(key=lambda c: c.start)
        return found

    def tag(self, text: str, persons: Iterable[Span] = ()) -> list[Mention]:
        """Every hit in the text as a mention, in reading order and without overlaps.
        ``persons`` are the spans of the people a caller found: with them, the chains of
        titles directly before or after a person are mentions too."""
        mentions = [Mention(c.start, c.end, text[c.start:c.end], c.assignments)
                    for c in self.candidates(text)]
        people = list(persons)
        if people:
            mentions += titles(text, self.candidates(text, title=True), people,
                               [(m.start, m.end) for m in mentions])
            mentions.sort(key=lambda m: m.start)
        return mentions


def _assignments(patterns: Sequence[_Pattern], tokens: list[Token], i: int,
                 ) -> tuple[Assignment, ...]:
    """The concepts behind the forms that matched one place, each with the kind of its
    match.  A listed hospital shuts out the town it stands in, a better kind a worse one."""
    found: list[tuple[Kind, Entry, str]] = []
    for pattern in patterns:
        words = [token.group() for token in tokens[i:i + len(pattern.normal)]]
        for listed in pattern.listed:
            kind = _kind(listed, pattern.normal, words)
            if kind is not None:
                found.append((kind, listed.entry, pattern.cls))
    found = [hit for hit in found if hit[1].cls != HOSPITAL_TOWN] or found
    best = min(_RANK[kind] for kind, _entry, _cls in found)
    chosen: dict[tuple[str, str], Assignment] = {}
    for kind, entry, cls in found:
        if _RANK[kind] == best:
            chosen.setdefault((entry.system, entry.code), Assignment(
                entry.system, entry.version, entry.code, entry.display, cls, kind, entry.term))
    return tuple(chosen[key] for key in sorted(chosen))


# -- titles ----------------------------------------------------------------------------------------
def _titles_before(text: str, candidates: Sequence[Candidate], boundary: int) -> list[Candidate]:
    """The unbroken chain of titles that ends right before ``boundary``, a person's start."""
    chain: list[Candidate] = []
    for candidate in reversed([c for c in candidates if c.end <= boundary]):
        if not beside(text[candidate.end:boundary]):
            break
        chain.insert(0, candidate)
        boundary = candidate.start
    return chain


def _titles_after(text: str, candidates: Sequence[Candidate], boundary: int) -> list[Candidate]:
    """The unbroken chain of titles that starts right after ``boundary``, a person's end."""
    chain: list[Candidate] = []
    for candidate in [c for c in candidates if c.start >= boundary]:
        if not beside(text[boundary:candidate.start]):
            break
        chain.append(candidate)
        boundary = candidate.end
    return chain


def titles(text: str, candidates: Sequence[Candidate], persons: Iterable[Span],
           taken: Iterable[Span] = ()) -> list[Mention]:
    """The titles directly before a person ("Prof. Dr. med. <person>") or after one ("<person>,
    Dipl.-Ing."), each unbroken chain as one mention with the concepts of its titles.
    ``candidates`` are the titles of the text in reading order
    (``Recogniser.candidates(text, title=True)``), ``persons`` the spans of the people a
    caller found.  A chain that overlaps a person, a span of ``taken`` or a chain before it
    is left out."""
    people = [(start, end) for start, end in persons if end > start]
    chains = [chain for start, end in people
              for chain in (_titles_before(text, candidates, start),
                            _titles_after(text, candidates, end)) if chain]
    occupied = people + [(start, end) for start, end in taken if end > start]
    found: list[Mention] = []
    for chain in sorted(chains, key=lambda c: (c[0].start, -c[-1].end)):
        start, end = chain[0].start, chain[-1].end
        if any(start < b and end > a for a, b in occupied):
            continue
        concepts = dict.fromkeys(a for part in chain for a in part.assignments)
        found.append(Mention(start, end, text[start:end], tuple(concepts)))
        occupied.append((start, end))
    return found


# -- from packages ---------------------------------------------------------------------------------
def recogniser_of(entries: Iterable[Entry], registry_numbers: bool = True) -> Recogniser:
    """The recogniser over some entries, wherever they come from (a store, or
    :func:`lexcor.entries_of` for packages without one).  The class of an entry is its
    type; an entry a package calls an abbreviation is matched only as written.  The towns
    that have a hospital come last, in their order, so that a listed hospital keeps its
    name."""
    found = Recogniser(registry_numbers)
    towns: list[Entry] = []
    for entry in entries:
        if entry.cls == HOSPITAL_TOWN:
            towns.append(entry)
        else:
            found.add(entry.term, entry.cls, True if entry.kind == "abbreviation" else None,
                      entry)
    for entry in sorted(towns, key=lambda e: (e.term, e.system, e.code)):
        found.add_place(entry.term, entry)
    return found


_recognisers: dict[tuple[object, ...], tuple[int, Recogniser]] = {}


def recogniser(store: Store, packages: Iterable[str] | None = None,
               classes: Iterable[str] | None = None) -> Recogniser:
    """The recogniser for a choice of packages and types of a store, built once and built
    again only when the store has changed.  ``classes`` names the types that are looked
    for (all when None): the towns that have a hospital are read with
    ``LOCATION_HOSPITAL``, registry numbers are found with ``ID``."""
    chosen = None if packages is None else tuple(sorted(packages))
    kept = None if classes is None else tuple(sorted(set(classes)))
    key = (store.key, chosen, kept)
    version = store.version()
    cached = _recognisers.get(key)
    if cached is None or cached[0] != version:
        read = None if kept is None else set(kept) - {HOSPITAL_TOWN}
        if read is not None and LOCATION_HOSPITAL in read:
            read.add(HOSPITAL_TOWN)
        cached = (version, recogniser_of(store.entries(chosen, read), kept is None or ID in kept))
        _recognisers[key] = cached
    return cached[1]


def tag(text: str, store: Store, packages: Iterable[str] | None = None,
        classes: Iterable[str] | None = None, persons: Iterable[Span] = ()) -> list[Mention]:
    """Where does this text name a hospital, a profession, a study, a registry number or an
    entry of another class?  The mentions come in reading order and do not overlap; each
    assignment says the type (``cls``), the concept and how the text spells it.  With
    ``persons``, the spans of the people a caller found, the titles directly beside them are
    mentions of the type ``NAME_TITLE``.  ``packages`` (URLs) and ``classes`` (types) narrow
    what is looked for."""
    return recogniser(store, packages, classes).tag(text, persons)
