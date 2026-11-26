# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""The forms under which an entry goes into the index.

A bare match of a list would tag half of every letter ("Bauer", "Leiter", "CARE"), so what
is indexed depends on the class of an entry (design, section 5.1):

- a **hospital** by its official name and by its main part (before a dash, without the legal
  form or an addition in brackets); a name made of generic words only ("Klinik für
  Geriatrische Rehabilitation") is left out, and a name of one word must say that it is a
  hospital ("Bergklinik", not "Nordland");
- a **town that has a hospital** by the short names hospitals go by: "Klinikum", "Krankenhaus"
  and the like before the town;
- a **profession** as entered, without the words of the classification that rarely name the
  patient's own ("Angehörige", "Betreuer");
- a **study** only when its name is an acronym ("CARE", "HoPe", "POEM3"), not a plain word;
- a **title** as entered, without the particles of names ("von", "zur");
- every other entry as entered.

These are the rules of PseudonyMed's identifier step, from which this module comes.
"""

from __future__ import annotations

import re

from lexcor.words import TRANSLITERATION

from lexident.types import ID, LOCATION_HOSPITAL, NAME_TITLE, PROFESSION

TOKEN = re.compile(r"[^\W\d_]\w*|\d+\w*")  # parts of hyphenated words are tokens of their own
MIN_LENGTH = 3
MAX_WORDS = 16

# -- hospitals -------------------------------------------------------------------------------------
_LEGAL_FORM = re.compile(
    r"[\s,]+(?:gemeinnützige\s+)?(?:g?GmbH(?:\s*&\s*Co\.?\s*KG)?|g?AG|KG|mbH|e\.\s?V\.|eV|SE"
    r"|KdöR|AöR|gGmbH)\.?\s*$", re.IGNORECASE)
_SEPARATOR = re.compile(r"\s+[–—-]\s+")
_BRACKET = re.compile(r"\s*\([^)]*\)")
# "Klinikum Augsburg": a generic word for a hospital before a town that has one
HOSPITAL_WORDS = (
    "Klinikum", "Klinik", "Kliniken", "Krankenhaus", "Kreisklinik", "Kreisklinikum",
    "Kreiskrankenhaus", "Stadtklinik", "Städtisches Klinikum", "Uniklinik", "Uniklinikum",
    "Universitätsklinik", "Universitätsklinikum", "Bezirksklinikum", "Bezirkskrankenhaus",
    "Spital", "Kantonsspital", "Landesklinikum", "Landeskrankenhaus", "Fachklinik",
)
# a name of one word must say that it is a hospital ("Bergklinik", not "Nordland")
_HOSPITAL_WORD = re.compile(
    r"(?i)klinik|clinic|spital|krankenhaus|sanatorium|hospital|zentrum|centrum")
_ADJECTIVE = re.compile(r"(?:isch|lich)(?:e[nrms]?)?$")
_GENERIC = frozenset({
    "klinik", "kliniken", "klinikum", "klinika", "krankenhaus", "krankenhaeuser", "fachklinik",
    "fachkliniken", "fachklinikum", "fachkrankenhaus", "tagesklinik", "nachtklinik",
    "rehaklinik", "rehabilitationsklinik", "reha", "rehabilitation", "rehabilitationszentrum",
    "fruehrehabilitation", "zentrum", "zentren", "centrum", "center", "abteilung", "ambulanz",
    "institutsambulanz", "praxis", "mvz", "medizinisches", "versorgungszentrum", "hospital",
    "spital", "spitaeler", "sanatorium", "kurklinik", "akutklinik", "privatklinik",
    "psychiatrie", "psychotherapie", "psychosomatik", "neurologie", "geriatrie", "orthopaedie",
    "chirurgie", "innere", "medizin", "kinder", "jugend", "jugendliche", "erwachsene",
    "kinder-", "jugendpsychiatrie", "gesundheit", "suchtmedizin", "sucht", "entwoehnung",
    "standort", "haus", "station", "tagesstaette", "wohnheim", "heim", "pflegeheim",
    "fuer", "und", "der", "die", "das", "des", "dem", "den", "am", "an", "im", "in", "zum",
    "zur", "st", "sankt", "gmbh", "ggmbh", "ag", "kg", "co", "ev", "mbh", "uniklinik",
    "universitaetsklinikum", "universitaetsklinik", "kreisklinik", "kreiskrankenhaus",
    "stadtklinik", "bezirksklinikum", "bezirkskrankenhaus", "landesklinik", "landeskrankenhaus",
    "allgemeines", "allgemeinkrankenhaus", "evangelisches", "katholisches", "staedtisches",
    "akademisches", "lehrkrankenhaus", "therapie", "therapiezentrum", "psychische",
    "psychischen", "psychiatrisch", "seelische", "seelischen", "behandlung", "pflege",
    "akutgeriatrie", "geriatrische", "neurologische", "psychiatrische", "psychosomatische",
})

# -- professions and studies -----------------------------------------------------------------------
# words of the classification of occupations that rarely name the patient's own profession
_NOT_PROFESSION = frozenset({
    "angehoerige", "angehoeriger", "ordner", "ordnerin", "mitglied", "partner", "partnerin",
    "spender", "spenderin", "halter", "halterin", "betreuer", "betreuerin", "patient",
    "patientin", "pate", "patin"})
# two capitals or a digit, and two letters: "CARE", "HoPe", "POEM3"
_ACRONYM = re.compile(r"(?=(?:.*[A-ZÄÖÜ]){2}|.*\d)(?=(?:.*[^\W\d_]){2})")


def norm(token: str) -> str:
    """A token as the index holds it: case-folded, with umlauts and ß written out."""
    return token.casefold().translate(TRANSLITERATION)


def _specific(name: str) -> bool:
    """Does the name of a hospital hold a word of its own (a place, a saint, a brand) and
    not generic words only?"""
    for token in TOKEN.findall(name):
        part = norm(token)
        if (len(part) >= 3 and part.isalpha() and part not in _GENERIC
                and not _ADJECTIVE.search(part)):
            return True
    return False


def hospital_forms(name: str) -> set[str]:
    """The official name of a hospital, its main part before a dash, and both without the
    legal form or an addition in brackets; only forms with a word of their own."""
    forms = {name, _SEPARATOR.split(name)[0]}
    forms |= {_LEGAL_FORM.sub("", f).strip(" ,") for f in forms}
    forms |= {_BRACKET.sub("", f).strip(" ,") for f in forms}
    return {f for f in forms if len(f) >= 6 and _specific(f)
            and (len(TOKEN.findall(f)) > 1 or _HOSPITAL_WORD.search(f))}


def town_forms(town: str) -> list[str]:
    """The short names of a hospital in this town: "Klinikum <town>", "Krankenhaus <town>"
    and the like, also without an addition in brackets ("Halle (Saale)")."""
    towns = dict.fromkeys((" ".join(town.split()), _BRACKET.sub("", town).strip()))
    return [f"{word} {name}" for name in towns if len(name) >= MIN_LENGTH
            for word in HOSPITAL_WORDS]


def title_forms(term: str) -> set[str]:
    """A title as entered; nothing for a particle of a name ("zur", "von")."""
    if len(term) < 2 or (term.islower() and len(term) <= 4):
        return set()
    return {term}


def study_forms(term: str) -> set[str]:
    """The acronym of a study as registered; nothing for a plain word ("Dekan", "Radix")."""
    if len(term) < MIN_LENGTH or not _ACRONYM.match(term):
        return set()
    return {term}


def word_forms(term: str, exact: bool | None = None) -> set[str]:
    """Any other entry as entered; one matched in nothing but its own spelling may be short
    ("Hb")."""
    return {term} if len(term) >= (2 if exact else MIN_LENGTH) else set()


def forms_for(term: str, cls: str, exact: bool | None = None) -> set[str]:
    """The forms under which an entry of a class goes into the index."""
    if cls == NAME_TITLE:
        return title_forms(term)
    if cls == ID:
        return study_forms(term)
    if cls == LOCATION_HOSPITAL:
        return hospital_forms(term)
    forms = word_forms(term, exact)
    if cls == PROFESSION:
        return {f for f in forms if norm(f) not in _NOT_PROFESSION}
    return forms
