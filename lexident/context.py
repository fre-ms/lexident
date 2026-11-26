# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Rules of context: where a word of a list identifies someone.

- A **profession** counts only with a cue directly before it ("gelernter Tischler", "arbeitet
  seit 2010 als Busfahrer", "ist Polizist", "Beruf: Lehrerin") or directly after it ("Lehrerin
  von Beruf", "als Koch tätig", "Landwirt im Ruhestand"), or in the paragraph of the social
  history; never after a form of address: "Bauer" after "Herr" is a name.
- The acronym of a **study** counts only with a word for study within forty characters in the
  same line.  Registry numbers (NCT, DRKS, ISRCTN, EU CT) count always, a EudraCT number
  behind its label.
- A **title** counts only directly beside a person who was found: separated from the person,
  or from the next title of a chain, by blanks, one comma and at most one line break.
- A hospital and every other class count wherever they stand.

These are the rules PseudonyMed has tried on some 730,000 characters of German prose
(design, section 5.1).
"""

from __future__ import annotations

import re

from lexident.types import ID, PROFESSION

Span = tuple[int, int]

# -- professions -----------------------------------------------------------------------------------
_PROFESSION_BEFORE = re.compile(
    r"(?i)(?:\b(?:gelernte?[nrms]?|ehemalige?[nrms]?|frühere?[nrms]?|pensionierte?[nrms]?"
    r"|berentete?[nrms]?|verrentete?[nrms]?|selbstst?ändige?[nrms]?|freiberufliche?[nrms]?"
    r"|ausgebildete?[nrms]?|angehende?[nrms]?|arbeitslose?[nrms]?)"
    r"|\b(?:arbeite[nt]?e?[nt]?|gearbeitet|tätig|beschäftigt|angestellt|jobbt|Tätigkeit|Arbeit"
    r"|Job|Stelle|Anstellung|zuletzt|Ausbildung|Umschulung|Lehre|Weiterbildung|Beruf|beruflich)"
    r"\b(?:[ \t]+\S+){0,4}?[ \t]+(?:als|zum|zur)"
    r"|\b(?:von[ \t]+Beruf|Beruf(?:sbezeichnung)?[ \t]*:|beruflich)"
    r"|\b(?:ist|war|sei|wäre|wurde|wird|bin)(?:[ \t]+(?:von[ \t]+Beruf|seit[ \t]+\S+|jetzt|früher"
    r"|dort|hier|eine?r?|gelernte?r?|ehemalige?r?))?)\s+$")
_PROFESSION_AFTER = re.compile(
    r"(?i)^[ \t]*,?[ \t]*(?:\S+[ \t]+){0,3}?(?:von[ \t]+Beruf|tätig|beschäftigt|angestellt"
    r"|gearbeitet|im[ \t]+Ruhestand|in[ \t]+Rente|berentet|a\.[ \t]?D\.)")
_SALUTATION = re.compile(r"(?i)\b(?:Herr|Herrn|Frau|Hr|Fr|Dr|Prof|Familie|Fam)\.?\s+$")
_SOCIAL_HISTORY = re.compile(
    r"(?i)\b(?:Sozialanamnese|Berufsanamnese|Sozial-\s*und\s*Berufsanamnese|Soziale\s+Situation"
    r"|Sozialanamnestisch|Beruf\s*:)")
_HEADING = re.compile(r"\n[A-ZÄÖÜ][\w /-]{2,40}:\s*(?:\n|$)")
_SENTENCE_END = re.compile(r"[.!?](?=\s+[A-ZÄÖÜ])|\n\s*\n")

# -- studies ---------------------------------------------------------------------------------------
_STUDY_CUE = re.compile(
    r"(?i)\b(?:Studie\w*|Studien\w*|Trial|Register\w*|Kohorte\w*|randomisiert\w*|eingeschlossen"
    r"|Einschluss|Teilnahme|teilnehm\w*|Proband\w*|Prüfzentrum|Prüfärzt\w*|Prüfarzt|Screening)\b")
_REGISTRY_NUMBER = re.compile(
    r"\b(?:NCT\d{8}|DRKS\d{8}|ISRCTN\d{8}|20\d{2}-5\d{5}-\d{2}-\d{2})\b")
_EUDRACT = re.compile(r"(?i)\bEudra\s?CT(?:[\s-]*(?:Nr\.?|No\.?|Nummer|number))?[\s:]*"
                      r"((?:19|20)\d{2}-\d{6}-\d{2})\b")

# -- titles ----------------------------------------------------------------------------------------
_BESIDE = re.compile(r"[ \t]*,?[ \t]*\n?[ \t]*")


def _sentence_start(text: str, start: int, boundary: int) -> int:
    """Where the sentence around ``start`` begins: after the last end of a sentence within
    80 characters, never before ``boundary``."""
    begin = max(0, start - 80, boundary)
    last = None
    for match in _SENTENCE_END.finditer(text, begin, start):
        last = match
    return last.end() if last is not None else begin


def profession_in_context(text: str, start: int, end: int, boundary: int = 0) -> bool:
    """Has the profession at ``start:end`` a cue directly before or after it, or does it
    stand in the paragraph of the social history?  A form of address before it makes it a
    name.  ``boundary`` is where the profession before this one ended: the first profession
    after a cue takes the cue ("arbeitet als Arzthelferin beim Hausarzt")."""
    before = text[_sentence_start(text, start, boundary):start]
    if _SALUTATION.search(before):
        return False  # "Herr Bauer": a name
    if _PROFESSION_BEFORE.search(before):
        return True
    sentence_end = _SENTENCE_END.search(text, end)
    if _PROFESSION_AFTER.search(text[end:min(end + 60, sentence_end.start() if sentence_end
                                             else len(text))]):
        return True
    window = text[max(0, start - 300, boundary):start]
    header = None
    for match in _SOCIAL_HISTORY.finditer(window):
        header = match
    return header is not None and not _HEADING.search(window, header.end())


def study_in_context(text: str, start: int, end: int) -> bool:
    """Does a word for study stand within 40 characters in the same line?"""
    before = text[max(0, start - 40):start].rsplit("\n", 1)[-1]
    after = text[end:end + 40].split("\n", 1)[0]
    return bool(_STUDY_CUE.search(before) or _STUDY_CUE.search(after))


def in_context(cls: str, text: str, start: int, end: int, boundary: int = 0) -> bool:
    """Does a hit pass the rule of context of its class?  A profession needs a cue, the
    acronym of a study a word for study nearby; every other class counts wherever it stands
    (titles are joined to their persons afterwards)."""
    if cls == PROFESSION:
        return profession_in_context(text, start, end, boundary)
    if cls == ID:
        return study_in_context(text, start, end)
    return True


def registry_numbers(text: str) -> list[Span]:
    """Where registry numbers of studies stand: NCT, DRKS, ISRCTN and EU CT numbers wherever
    they are, a EudraCT number behind its label; in reading order, and of two that overlap
    the longer one."""
    spans = [(m.start(), m.end()) for m in _REGISTRY_NUMBER.finditer(text)]
    spans += [(m.start(1), m.end(1)) for m in _EUDRACT.finditer(text)]
    kept: list[Span] = []
    for start, end in sorted(spans, key=lambda span: (span[0], -span[1])):
        if not kept or start >= kept[-1][1]:
            kept.append((start, end))
    return kept


def beside(between: str) -> bool:
    """Do a title and its neighbour stand side by side: only blanks, one comma and at most
    one line break between them?"""
    return _BESIDE.fullmatch(between) is not None
