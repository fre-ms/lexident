# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Recognition: where does a text name a hospital, a profession, a study, a title?

The entries of the packages are indexed in the forms their class allows
(:mod:`lexident.forms`), a text is searched token by token for the longest entry, and an
entry counts only where the rule of context of its class holds (:mod:`lexident.context`).

- Upper and lower case do not matter, except that a word entered with a capital needs one in
  the text ("Klinikum halle" is no hospital), and umlauts may be written out.
- A German inflection ending is allowed on a word of four or more letters ("Klinikums").
- Titles, studies and what a package calls an abbreviation match in nothing but their
  registered spelling.
- The words of an entry may be separated by up to six characters of blanks and punctuation,
  not by an empty line.
- Every listed spelling is looked for.  Two entries are one form, with both entries behind
  it, only when they match the very same texts: the same class, the same words once case is
  folded and umlauts are written out, the same closing full stop or bracket, and the same
  capitals at the start of their words or, where nothing but the registered spelling
  counts, the same spelling of every word.
- **Every package and class answers for itself.**  The entries of one class in one package
  are read on their own: from each word on, the longest of them whose rule of context holds
  is a place, a shorter one inside it is not given unless it is asked for (``nested``: then
  it is given as a part of the place, without its rule being asked again), and the next
  place begins after it.  What another package or another class finds has no say in
  it, so their places may overlap: "Klinikum Nord" as a hospital, and "Klinikum" or "Nord"
  as an entry of another class or of another package, each where its own rule holds.
- **One mention for one span.**  Whatever stands at exactly the same words is one mention
  with the assignments of every class, every concept and every package that lists them, by
  package, code and class.  Neither the order of the entries nor the name or code of a
  package has a say in what is found.  A registry number of a study is found wherever it
  stands, and at a listed place it is one more assignment of it.
- **A better kind of match shuts out a worse one** within one package and class: where a
  term is listed as written, no other term of that package and class is assigned to the same
  words by its stem.  Another package or class that matches the words by a worse kind is
  assigned too, with its own kind.  A listed hospital shuts out the town it stands in at the
  very same words, whatever its package.
- **The first profession after a cue takes it**, counted within one package: a later
  profession of that package no longer reaches back to the cue.
- **Titles count only beside a person**, and those of all packages stand in one chain: a
  title counts directly at a person or directly at a title that counts, whichever package
  lists it, and the chain is one mention.

:meth:`Recogniser.tag` gives the mentions by these rules; they may overlap and come by their
start, then their end.  :meth:`Recogniser.candidates` gives places that do not overlap, as a
program needs them that replaces what it finds: from each word on the longest span over all
packages and classes, with every class that counts there, and the next place after it.

The result is deterministic and does not depend on the order in which the entries are taken
in.  These are the rules of PseudonyMed's identifier step, from which this module comes, but
for four things: every spelling is looked for (there the first of two decides), a place has
every class that counts there (there one, and which one may change from run to run), every
package and class answers for itself (there all are one list, and places do not overlap),
and a registry number is given once.  A mention says more than a hit there did: the concepts
behind it and how the text spells them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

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
Group = tuple[str, str] | None  # a package and a class; None: all read as one
Hit = tuple[Kind, Entry, str]  # how an entry matched a place, and as which class


@dataclass(frozen=True)
class _Listed:
    """An entry behind a form: the words of the form as this entry spells them."""

    original: tuple[str, ...]
    entry: Entry


@dataclass
class _Pattern:
    """One indexed form: its words as typed and normalised, and the entries that list it.
    All of them match the same texts; they may differ in how they write an umlaut."""

    normal: tuple[str, ...]
    original: tuple[str, ...]
    cls: str
    exact: bool  # the registered spelling only
    closing: str  # the full stop or bracket the form ends with ("Dr. med.", "Halle (Saale)")
    listed: list[_Listed]
    systems: set[str]  # the packages that list it


@dataclass
class _Reach:
    """How far one package-and-class has read."""

    until: int = 0  # where its present place ends
    boundary: int = 0  # where its last profession ended: the first one after a cue takes it


@dataclass
class _Found:
    """A place one package-and-class found: its span and how its entries matched it."""

    start: int
    end: int
    hits: list[Hit]


@dataclass(frozen=True)
class Candidate:
    """A place in a text that entries match, their rules of context passed: its span in
    code points and the concepts it may mean, of every class that counts there."""

    start: int
    end: int
    assignments: tuple[Assignment, ...] = ()

    @property
    def classes(self) -> tuple[str, ...]:
        """The types of the place: the classes of its assignments, each once, by name."""
        return tuple(sorted({assignment.cls for assignment in self.assignments}))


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


def _kind(original: tuple[str, ...], normal: tuple[str, ...], words: Sequence[str]) -> Kind:
    """How the words of a text that match a form spell it as one entry writes it."""
    kind = Kind.AS_WRITTEN
    for written, form, word in zip(original, normal, words, strict=True):
        if word.casefold() == written.casefold():
            continue
        if norm(word) != form:
            return Kind.INFLECTED
        kind = Kind.VARIANT
    return kind


class Recogniser:
    """The entries of some packages with their matcher."""

    name = "lexident"

    def __init__(self, registry_numbers: bool = True) -> None:
        self.registry_numbers = registry_numbers  # NCT, DRKS and the like as hits of type ID
        self.index: dict[str, list[_Pattern]] = {}
        self.per_class: dict[str, int] = {}  # entries with a form in the index, per class
        self._known: dict[tuple[object, ...], _Pattern] = {}

    @property
    def count(self) -> int:
        """How many entries have a form in the index, over all classes."""
        return sum(self.per_class.values())

    def add(self, term: str, cls: str, exact: bool | None = None,
            entry: Entry | None = None) -> int:
        """Take one entry in (a hospital with its short forms, a town that has a hospital
        with the names of its hospital); returns how many forms it brought that were not
        there.  ``exact`` asks for the registered spelling and nothing else (when None:
        titles and studies only).  ``entry`` is the concept a hit is assigned to; without it
        a hit says its class and the term."""
        term = " ".join(term.split())
        if cls == HOSPITAL_TOWN:
            return self.add_place(term, entry)
        if entry is None:
            entry = Entry(term, "", "", "", "", cls, "", "abbreviation" if exact else "synonym")
        taken = [new for new in (self._form(form, cls, exact, entry)
                                 for form in sorted(forms_for(term, cls, exact)))
                 if new is not None]
        if taken:
            self.per_class[cls] = self.per_class.get(cls, 0) + 1
        return sum(taken)

    def add_place(self, town: str, entry: Entry | None = None) -> int:
        """Take in the short names of a hospital for a town that has one: "Klinikum <town>",
        "Krankenhaus <town>" and the like, also without an addition in brackets ("Halle
        (Saale)"); returns how many forms that were not there.  The town itself is never
        tagged."""
        if entry is None:
            entry = Entry(" ".join(town.split()), "", "", "", "", HOSPITAL_TOWN, "", "synonym")
        return sum(self._form(form, LOCATION_HOSPITAL, None, entry) or 0
                   for form in town_forms(town))

    def _form(self, form: str, cls: str, exact: bool | None, entry: Entry) -> int | None:
        """Index one form (1), or note the entry behind the form that is there already and
        matches the very same texts (0); None for a form that is empty or too long."""
        original = tuple(TOKEN.findall(form))
        if not original or len(original) > MAX_WORDS:
            return None
        normal = tuple(norm(t) for t in original)
        if exact is None:
            exact = cls in REGISTERED_SPELLING
        closing = form[-1] if form[-1] in ".)" else ""
        # what a text must show beyond the words: their spelling, or only their capitals
        spelling = original if exact else tuple(word[:1].isupper() for word in original)
        key = (normal, cls, exact, spelling, closing)
        known = self._known.get(key)
        if known is not None:
            known.listed.append(_Listed(original, entry))
            known.systems.add(entry.system)
            return 0
        pattern = _Pattern(normal, original, cls, exact, closing, [_Listed(original, entry)],
                           {entry.system})
        self._known[key] = pattern
        self.index.setdefault(normal[0], []).append(pattern)
        return 1

    # -- matching ----------------------------------------------------------------------------------
    def _starting_at(self, text: str, tokens: list[Token], i: int) -> list[tuple[int, _Pattern]]:
        """Every form that matches from token ``i`` on, with the place where it ends: the
        forms listed under the token as it stands and those under its stems."""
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

    def _read(self, text: str, title: bool, apart: bool, nested: bool = False,
              ) -> dict[Group, list[_Found]]:
        """The places of a text, for every package-and-class on its own (``apart``) or for
        all read as one.  Each reads from left to right: at a word where it is free, the
        longest span at which an entry of the wanted kind (titles, or the rest) passes the
        rule of context of its class is a place, with every entry that matches exactly that
        span and passes; the next place begins after it.  With ``nested`` the shorter entries
        inside a place are given too: they are part of a place that counts, so the rule of
        context is not asked again."""
        tokens = list(TOKEN.finditer(text))
        reach: dict[Group, _Reach] = {}
        found: dict[Group, list[_Found]] = {}
        for i, token in enumerate(tokens):
            start = token.start()
            ending: dict[Group, dict[int, list[_Pattern]]] = {}
            for end, pattern in self._starting_at(text, tokens, i):
                if (pattern.cls == NAME_TITLE) != title:
                    continue
                groups: Iterable[Group] = ([(system, pattern.cls) for system in pattern.systems]
                                           if apart else (None,))
                for group in groups:
                    ending.setdefault(group, {}).setdefault(end, []).append(pattern)
            for group, ends in ending.items():
                state = reach.setdefault(group, _Reach())
                inside = start < state.until
                if inside and not nested:
                    continue
                for end in sorted(ends, reverse=True):
                    if inside and end > state.until:
                        continue
                    counting = {pattern.cls for pattern in ends[end]}
                    if not inside:
                        counting = {cls for cls in counting
                                    if in_context(cls, text, start, end, state.boundary)}
                    if not counting:
                        continue
                    found.setdefault(group, []).append(_Found(start, end, _hits(
                        [pattern for pattern in ends[end] if pattern.cls in counting], tokens, i,
                        group[0] if group else None)))
                    if not inside:
                        state.until, inside = end, True
                        if PROFESSION in counting:
                            state.boundary = end
                    if not nested:
                        break
        return found

    def candidates(self, text: str, title: bool = False) -> list[Candidate]:
        """The places of a text that do not overlap, in reading order: all packages and
        classes are read as one, the longest span from a word on is the place, with every
        class that counts there, and the next place begins after it.  Registry numbers of
        studies are among them where no place lies.  With ``title`` the titles instead and
        nothing else: they count only beside a person (:func:`titles`)."""
        found = [Candidate(place.start, place.end, _assignments(place.hits))
                 for place in self._read(text, title, apart=False).get(None, [])]
        if title or not self.registry_numbers:
            return found
        places = {(candidate.start, candidate.end): candidate for candidate in found}
        for start, end in registry_numbers(text):
            at = places.get((start, end))
            if at is not None:
                places[start, end] = Candidate(start, end, _ordered((*at.assignments,
                                                                     REGISTRY_NUMBER)))
            elif not any(start < b and end > a for a, b in places):
                places[start, end] = Candidate(start, end, (REGISTRY_NUMBER,))
        return sorted(places.values(), key=lambda candidate: candidate.start)

    def tag(self, text: str, persons: Iterable[Span] = (), nested: bool = False,
            ) -> list[Mention]:
        """Every mention in the text, by its start, then its end.  Every package and class
        answers for itself, so mentions may overlap; what stands at exactly the same words
        is one mention with all its assignments.  ``persons`` are the spans of the people a
        caller found: with them, the chains of titles directly before or after a person are
        mentions too, the titles of every package in one chain.  ``nested`` asks for the
        shorter entries of a package and class inside its longer ones as well (not inside a
        chain of titles)."""
        hits: dict[Span, list[Hit]] = {}
        for found in self._read(text, title=False, apart=True, nested=nested).values():
            for place in found:
                hits.setdefault((place.start, place.end), []).extend(place.hits)
        assigned = {span: _assignments(found) for span, found in hits.items()}
        if self.registry_numbers:
            for span in registry_numbers(text):
                assigned[span] = _ordered((*assigned.get(span, ()), REGISTRY_NUMBER))
        people = list(persons)
        if people:
            listed: dict[Span, list[Hit]] = {}
            for found in self._read(text, title=True, apart=True).values():
                for place in found:
                    listed.setdefault((place.start, place.end), []).extend(place.hits)
            places = [Candidate(start, end, _assignments(found))
                      for (start, end), found in sorted(listed.items())]
            for chain in titles(text, places, people):
                span = (chain.start, chain.end)
                assigned[span] = _ordered((*assigned.get(span, ()), *chain.assignments))
        return [Mention(start, end, text[start:end], assignments)
                for (start, end), assignments in sorted(assigned.items())]


def _hits(patterns: Sequence[_Pattern], tokens: list[Token], i: int,
          system: str | None) -> list[Hit]:
    """How the entries behind these forms match the words from token ``i`` on: those of one
    package when ``system`` names it, else all."""
    found: list[Hit] = []
    for pattern in patterns:
        words = [token.group() for token in tokens[i:i + len(pattern.normal)]]
        found += [(Kind.AS_WRITTEN if pattern.exact
                   else _kind(listed.original, pattern.normal, words), listed.entry, pattern.cls)
                  for listed in pattern.listed if system is None or listed.entry.system == system]
    return found


def _ordered(assignments: Iterable[Assignment]) -> tuple[Assignment, ...]:
    """The assignments of a mention in their fixed order: by package, code and class."""
    return tuple(sorted(assignments, key=lambda a: (a.system, a.code, a.cls)))


def _assignments(found: Sequence[Hit]) -> tuple[Assignment, ...]:
    """The assignments of the entries that match one place, each concept once per class, by
    package, code and class.  A listed hospital shuts out the town it stands in; within one
    package and class a better kind shuts out a worse one; of two terms of one concept the
    first by its letters is named."""
    if any(cls == LOCATION_HOSPITAL and entry.cls != HOSPITAL_TOWN for _kind, entry, cls in found):
        found = [hit for hit in found if hit[1].cls != HOSPITAL_TOWN]
    best: dict[tuple[str, str], int] = {}
    for kind, entry, cls in found:
        best[entry.system, cls] = min(best.get((entry.system, cls), _RANK[kind]), _RANK[kind])
    chosen: dict[tuple[str, str, str], Assignment] = {}
    for kind, entry, cls in sorted(found, key=lambda hit: (hit[1].system, hit[1].code, hit[2],
                                                           hit[1].term)):
        if _RANK[kind] == best[entry.system, cls]:
            chosen.setdefault((entry.system, entry.code, cls), Assignment(
                entry.system, entry.version, entry.code, entry.display, cls, kind, entry.term,
                package=entry.package, package_version=entry.package_version,
                terminal=entry.terminal))
    return tuple(chosen.values())


# -- titles ----------------------------------------------------------------------------------------
def _chain(text: str, places: Sequence[Candidate], boundary: int, before: bool,
           ) -> list[Candidate]:
    """The titles that count on one side of a person: those that stand directly at
    ``boundary`` (before the person's start, or after the person's end), those that stand
    directly at one of these on its far side, and so on.  The places may overlap, as the
    titles of several packages do."""
    nearest = sorted(places, key=(lambda c: -c.end) if before else (lambda c: c.start))
    counting: dict[Span, Candidate] = {}
    edges, seen = [boundary], {boundary}
    while edges:
        edge = edges.pop()
        for place in nearest:
            if place.end > edge if before else place.start < edge:
                continue
            if not beside(text[place.end:edge] if before else text[edge:place.start]):
                break  # and so does every place further away
            counting[place.start, place.end] = place
            far = place.start if before else place.end
            if far not in seen:
                seen.add(far)
                edges.append(far)
    return [counting[span] for span in sorted(counting)]


def titles(text: str, candidates: Sequence[Candidate], persons: Iterable[Span],
           taken: Iterable[Span] = ()) -> list[Mention]:
    """The titles directly before a person ("Prof. Dr. med. <person>") or after one ("<person>,
    Dipl.-Ing."), each unbroken chain as one mention from its first title to its last, with
    the concepts of all its titles.  ``candidates`` are the titles of the text
    (``Recogniser.candidates(text, title=True)``; those of several packages may overlap),
    ``persons`` the spans of the people a caller found.  A chain that overlaps a person, a
    span of ``taken`` or a chain before it is left out."""
    people = [(start, end) for start, end in persons if end > start]
    chains = [chain for start, end in people
              for chain in (_chain(text, candidates, start, before=True),
                            _chain(text, candidates, end, before=False)) if chain]
    occupied = people + [(start, end) for start, end in taken if end > start]
    found: list[Mention] = []
    for chain in sorted(chains, key=lambda c: (min(p.start for p in c), -max(p.end for p in c))):
        start, end = min(place.start for place in chain), max(place.end for place in chain)
        if any(start < b and end > a for a, b in occupied):
            continue
        concepts = dict.fromkeys(a for place in chain for a in place.assignments)
        found.append(Mention(start, end, text[start:end], _ordered(concepts)))
        occupied.append((start, end))
    return found


# -- from packages ---------------------------------------------------------------------------------
def recogniser_of(entries: Iterable[Entry], registry_numbers: bool = True) -> Recogniser:
    """The recogniser over some entries, wherever they come from (a store, or
    :func:`lexcor.entries_of` for packages without one) and in whatever order.  The class of
    an entry is its type, a town that has a hospital gives the names of its hospital, and an
    entry a package calls an abbreviation is matched only as written."""
    found = Recogniser(registry_numbers)
    for entry in entries:
        found.add(entry.term, entry.cls, True if entry.kind == "abbreviation" else None, entry)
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
        classes: Iterable[str] | None = None, persons: Iterable[Span] = (),
        nested: bool = False) -> list[Mention]:
    """Where does this text name a hospital, a profession, a study, a registry number or an
    entry of another class?  The mentions come by their start, then their end; each
    assignment says the type (``cls``), the concept and how the text spells it.  Every
    package and class answers for itself: one mention carries what stands at exactly the
    same words in every class and package, and mentions of different packages or classes may
    overlap.  With ``persons``, the spans of the people a caller found, the titles directly
    beside them are mentions of the type ``NAME_TITLE``.  ``nested`` asks for the shorter
    entries of a package and class inside its longer ones as well.  ``packages`` (URLs) and
    ``classes`` (types) narrow what is looked for."""
    return recogniser(store, packages, classes).tag(text, persons, nested)
