# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""What the two checks against PseudonyMed share: PseudonyMed's recogniser with lexident's
rules in place of its own, and the reading of a difference between the two.

lexident has three rules of its own (``lexident/recognise.py`` says them in full):

1. **Every listed spelling is looked for.**  PseudonyMed keeps one form for the words of an
   entry in a class, the first it is given; lexident keeps a form for every spelling that
   matches other texts.  So lexident finds more, and may find another hit at a place.
2. **The choice between classes is fixed.**  Where entries of two classes match the same
   words, one as written and one by its stem, PseudonyMed tries them in the order of a set,
   which changes from run to run; lexident tries the word as it stands first.
3. **A registry number is given once.**  PseudonyMed's ``candidates`` give a number twice
   where a EudraCT label stands before a number of the newer EU CT form, and its pipeline
   drops the second.

This module is imported by the scripts beside it after they have set PseudonyMed's data
folder to a temporary one.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pseudonymed.detection import identifiers as pseudonymed

from lexident.types import ID, LOCATION_HOSPITAL, NAME_TITLE, OTHER, PROFESSION

TYPE = {pseudonymed.CATEGORY_HOSPITAL: LOCATION_HOSPITAL,
        pseudonymed.CATEGORY_PROFESSION: PROFESSION, pseudonymed.CATEGORY_STUDY: ID,
        pseudonymed.CATEGORY_TITLE: NAME_TITLE, pseudonymed.CATEGORY_OTHER: OTHER}
CUE_REACH = 300  # how far before a profession the rule of context looks
Hits = list[tuple[int, int, str]]


class Fixed(pseudonymed.Recogniser):
    """PseudonyMed's recogniser with the second rule: the forms listed under the token as it
    stands are tried first, then those under its stems, and not in the order of a set."""

    def _starting_at(self, text: str, tokens: list[Any], i: int) -> list[Any]:
        word = pseudonymed._norm(tokens[i].group())
        keys = [word, *(word[:-len(s)] for s in pseudonymed._SUFFIXES
                        if word.endswith(s) and len(word) > len(s) + 3)]
        found = []
        for key in keys:
            for pattern in self.index.get(key, ()):
                end = self._end_of(text, tokens, i, pattern)
                if end is not None:
                    found.append((end, pattern))
        return found


class WithEverySpelling(Fixed):
    """PseudonyMed's recogniser with the first rule as well: two forms of one class are one
    form only when they match the very same texts."""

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


def given(recogniser: Any, text: str) -> tuple[Hits, Hits]:
    """The hits and the titles of a recogniser of either library on a text as (start, end,
    type), a registry number PseudonyMed gives twice counted once (the third rule)."""
    found = recogniser.candidates(text), recogniser.candidates(text, title=True)
    if not isinstance(recogniser, pseudonymed.Recogniser):
        hits, titles = ([(c.start, c.end, c.cls) for c in part] for part in found)
        return hits, titles
    hits, titles = ([(c.start, c.end, TYPE.get(c.category, c.category)) for c in part]
                    for part in found)
    return [hit for n, hit in enumerate(hits)
            if not any(hit[0] < end and hit[1] > start for start, end, _type in hits[:n])], titles


def made_way(hit: tuple[int, int, str], beyond: Sequence[tuple[int, int, str]]) -> bool:
    """Has a hit of PseudonyMed that lexident does not give made way for one in another
    spelling: does a hit beyond PseudonyMed's lie on it, or did a profession beyond
    PseudonyMed's take the cue before it?"""
    start, end, kind = hit
    return any((start < b and end > a) or (kind == PROFESSION == other
                                           and start - CUE_REACH <= b <= start)
               for a, b, other in beyond)


def beside(theirs: Hits, ours: Hits, also: Sequence[tuple[int, int, str]] = (),
           ) -> tuple[Hits, Hits, Hits]:
    """What lexident gives beyond PseudonyMed; what of PseudonyMed's it does not give because
    it made way (for one of these, or for one of ``also``); and what of PseudonyMed's it does
    not give without that reason."""
    beyond = sorted(set(ours) - set(theirs))
    missing = sorted(set(theirs) - set(ours))
    way = [hit for hit in missing if made_way(hit, [*beyond, *also])]
    return beyond, way, [hit for hit in missing if hit not in way]
