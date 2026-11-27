# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""lexident against PseudonyMed's identifier step on invented lists and invented texts: the
second check, beside ``pseudonymed_equivalence.py``.  No list of PseudonyMed is read.

    PYTHONPATH=LEXCOR:LEXIDENT PSEUDONYMED/.venv/bin/python pseudonymed_differential.py \
        [--rounds N] [--seed S] [--work FOLDER]

Run with the Python of a PseudonyMed checkout.  What is checked:

1. The patterns and word lists of the rules: they must be the same, character for character.
2. In every round a list is invented (up to sixty entries of one to four words in six
   classes and three packages, with capitals, endings, brackets and full stops in odd
   places, and some towns) and forty texts are made of the entries, of cues, of registry
   numbers and of gaps of every kind, with persons at random places and beside titles.
   ``pseudonymed_rule.py`` says lexident's four rules and holds PseudonyMed's recogniser with
   these rules in place of its own.

   - lexident's ``candidates`` give exactly what PseudonyMed with lexident's rules gives
     when it reads all lists as one, and lexident's ``tag`` gives exactly what its
     recognisers for every package and class give together, the chains of titles beside
     the persons included.
   - ``tag`` gives the same, concepts and kinds of match included, when lexident takes the
     entries in the opposite order from packages of other names; and what it gives with
     ``nested`` holds everything it gives without.
   - Every hit of PseudonyMed as it is and every chain of titles of its ``find_titles``,
     ``tag`` gives too: a mention with the same span that has PseudonyMed's type among its
     types.  What ``tag`` gives beyond them is counted; what it does not give must have made
     way (a mention with another span lies on it, or the professions before it are not the
     same for both, each package counting the first profession after a cue for itself).

   Any other difference fails the run.
3. The forms of twenty thousand invented entries in every class.

Which class PseudonyMed as it is gives where an entry and its stem are listed in two classes
changes with the hash seed of the run (``PYTHONHASHSEED``); for eight such pairs made on
purpose it is printed how often it is the class of the stem, where lexident gives both.

PseudonyMed's data folder is set to a temporary folder before anything of it is imported.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import random
import sys
import tempfile
from pathlib import Path
from typing import Any

parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
parser.add_argument("--rounds", type=int, default=250, help="lists to invent (forty texts each)")
parser.add_argument("--seed", type=int, default=1, help="seed of the invention")
parser.add_argument("--work", type=Path, help="where the temporary folder is made")
args = parser.parse_args()

scratch = tempfile.TemporaryDirectory(prefix="differential", dir=args.work)
os.environ.update(PSEUDONYMED_DATENORDNER=scratch.name, PSEUDONYMED_LEXIKON="0",
                  PSEUDONYMED_SPRACHE="de", LEXCOR_DATA=scratch.name)  # nothing of the user's
for variable in ("ANONYMED_LEXIKON", "ANONYMED_DATENORDNER"):
    os.environ.pop(variable, None)

from lexcor import Entry  # noqa: E402
from lexcor.words import SUFFIXES, TRANSLITERATION  # noqa: E402
from pseudonymed.core.model import Hit, Kind, Patient  # noqa: E402
from pseudonymed.detection import identifiers as pseudonymed  # noqa: E402
from pseudonymed.document.text_file import text_page  # noqa: E402
from pseudonymed.pseudonyms.assignment import PseudonymAssignment  # noqa: E402

import lexident  # noqa: E402
from lexident import context, forms, recognise  # noqa: E402
from lexident.types import NAME_TITLE  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pseudonymed_rule import (  # noqa: E402
    TYPE,
    AllAsOne,
    EachForItself,
    Places,
    beside,
    given,
    overlapping,
    tagged,
    together,
)
from pseudonymed_rule import chains as chains_of  # noqa: E402

CLASSES = ("Klinik", "Klinik", "Beruf", "Beruf", "Studie", "Titel", "Titel", "Sonstiges", "Eigene")
WORDS = ("Muster Tischler Koch Bauer Klinik Klinikum Nord Süd Zebra Luna Arzt Ärztin Musterstadt"
         " Aue Dr med Prof Dipl Ing MBA Halle Saale Heim Zentrum Sankt Georg Pilot Lehrer"
         " Lehrerin GmbH für Geriatrie und am See Straße Bäcker Köchin POEM3 HoPe Kur Bad e V"
         " Fachklinik Krankenhaus Spital Rehabilitation gGmbH AG von zur Größe Fuß").split()
CUES = ("arbeitet als", "von Beruf", "Herr", "Frau", "Studie", "Sozialanamnese:\n", "Beruf:",
        "ist", "war", "gelernter", "im Ruhestand", "Teilnahme an der", "Befund:\n", "tätig",
        "NCT01234567", "EudraCT-Nr. 2019-001234-56", "EudraCT 2023-501234-12-00", "DRKS00012345",
        "2023-501234-12-00", "Dr.", "Prof.", "Fam.", "zuletzt als", "Ausbildung zur",
        "randomisiert", "Register", "a.D.", "in Rente", "Klinikum", "Kreiskrankenhaus",
        "Städtisches Klinikum", "Uniklinik")
JOINS = (" ", " ", " ", " ", "-", " – ", ". ", " (", "/", " & ", ", ")
GAPS = (" ", " ", " ", " ", " ", ", ", ". ", "\n", "\n\n", "-", " (", ") ", ": ", "; ", "  ", " – ",
        ".", "\t", ",\n", " / ")
TOWNS = ("Musterstadt", "Halle (Saale)", "Aue", "Bad Muster", "Süd", "See", "Sankt Georg",
         "musterstadt", "Muster  stadt (Aue)")
TEXTS_PER_LIST = 40
PACKAGES = ("urn:x-bench:one", "urn:x-bench:two", "urn:x-bench:three")
RENAMED = ("https://example.org/z", "urn:x-bench:a", "urn:x-bench:m")
# an entry and its stem, to be listed in two classes: which class gets the entry's wording?
PAIRS = (("Musters", "Muster"), ("Muster", "Musters"), ("Tischlern", "Tischler"),
         ("Heimen", "Heim"), ("Bauern", "Bauer"), ("Zentrums", "Zentrum"), ("Kuren", "Kure"),
         ("Pilot", "Piloten"))
rng = random.Random(args.seed)


def same_rules() -> int:
    """Are the patterns and word lists of both the same?  Returns how many patterns."""
    patterns = (
        ("_TOKEN", forms.TOKEN), ("_GAP", recognise._GAP), ("_LEGAL_FORM", forms._LEGAL_FORM),
        ("_SEPARATOR", forms._SEPARATOR), ("_BRACKET", forms._BRACKET),
        ("_HOSPITAL_WORD", forms._HOSPITAL_WORD), ("_ACRONYM", forms._ACRONYM),
        ("_PROFESSION_BEFORE", context._PROFESSION_BEFORE),
        ("_PROFESSION_AFTER", context._PROFESSION_AFTER), ("_SALUTATION", context._SALUTATION),
        ("_SOCIAL_HISTORY", context._SOCIAL_HISTORY), ("_HEADING", context._HEADING),
        ("_SENTENCE_END", context._SENTENCE_END), ("_STUDY_CUE", context._STUDY_CUE),
        ("_STUDY_ID", context._REGISTRY_NUMBER), ("_EUDRACT", context._EUDRACT))
    for name, ours in patterns:
        theirs = getattr(pseudonymed, name)
        assert (theirs.pattern, theirs.flags) == (ours.pattern, ours.flags), name
    assert tuple(pseudonymed._HOSPITAL_WORDS) == tuple(forms.HOSPITAL_WORDS)
    assert set(pseudonymed._GENERIC) == set(forms._GENERIC)
    assert set(pseudonymed._NOT_PROFESSION) == set(forms._NOT_PROFESSION)
    assert tuple(pseudonymed._SUFFIXES) == tuple(SUFFIXES)
    assert pseudonymed._TRANS == TRANSLITERATION
    assert (pseudonymed.MIN_LENGTH, pseudonymed.MAX_WORDS) == (forms.MIN_LENGTH, forms.MAX_WORDS)
    return len(patterns)


def spelt(word: str) -> str:
    """A word as a text may spell it: mostly as it is, else in capitals or small letters,
    with umlauts written out, with an ending, or cut short."""
    choice = rng.random()
    if choice < 0.55:
        return word
    if choice < 0.65:
        return word.upper()
    if choice < 0.75:
        return word.lower()
    if choice < 0.80:
        return word.capitalize()
    if choice < 0.88:
        return word.translate(TRANSLITERATION)
    if choice < 0.97:
        return word + rng.choice(SUFFIXES)
    return word[:-1]


def entry() -> str:
    """An invented entry of one to four words."""
    words = [rng.choice(WORDS) for _ in range(rng.choice((1, 1, 1, 2, 2, 3, 4)))]
    term = words[0]
    for word in words[1:]:
        term += rng.choice(JOINS) + word
    if rng.random() < 0.2:
        term = spelt(term)
    return term + rng.choice(("", "", "", ".", ")", " GmbH", " e. V.", " (Aue)"))


def document(listed: list[str]) -> str:
    """An invented text of entries, cues, names of hospitals by their town, and words."""
    parts = []
    for _ in range(rng.randint(20, 70)):
        choice = rng.random()
        if choice < 0.35:
            parts.append(spelt(rng.choice(listed)))
        elif choice < 0.60:
            parts.append(rng.choice(CUES))
        elif choice < 0.70:
            parts.append(rng.choice(forms.HOSPITAL_WORDS) + " " + spelt(rng.choice(TOWNS)))
        else:
            parts.append(spelt(rng.choice(WORDS)))
        parts.append(rng.choice(GAPS))
    return "".join(parts)


def persons(text: str, titles: Places) -> list[tuple[int, int]]:
    """Invented persons: some tokens anywhere, an empty span, and tokens right beside
    titles, where chains form."""
    tokens = list(forms.TOKEN.finditer(text))
    people = []
    for _ in range(rng.randint(0, 4)):
        first = rng.randrange(len(tokens))
        last = min(len(tokens) - 1, first + rng.randint(0, 2))
        people.append((tokens[first].start(), tokens[last].end()))
    if rng.random() < 0.2:
        people.append((5, 5))
    for start, end, _cls in rng.sample(titles, min(len(titles), rng.randint(0, 3))):
        after = [t for t in tokens if t.start() >= end][:rng.randint(1, 2)]
        before = [t for t in tokens if t.end() <= start][-rng.randint(1, 2):]
        side = after if rng.random() < 0.6 else before
        if side:
            people.append((side[0].start(), side[-1].end()))
    return people


def found_by_pseudonymed(text: str, recogniser: Any, assignment: Any,
                         people: list[tuple[int, int]]) -> Places:
    """What PseudonyMed as it is gives on a text: its hits as its pipeline keeps them, and
    the chains of titles its ``find_titles`` gives beside these persons, the persons and the
    hits being what is there already."""
    hits, _titles = given(recogniser, text)
    existing = [Hit(page=0, start=a, end=b, text=text[a:b], kind=Kind.NAME, rule="ner.person",
                    pseudonym="Person ABCDEF") for a, b in people]
    existing += [Hit(page=0, start=a, end=b, text=text[a:b], kind=Kind.IDENTIFIER,
                     rule="identifikator.x", pseudonym="[X ABCDEF]") for a, b, _types in hits]
    return sorted(hits + [(hit.start, hit.end, (NAME_TITLE,)) for hit in pseudonymed.find_titles(
        text_page(text), recogniser, assignment, existing)])


def decided_by_hash_seed() -> int:
    """Of the pairs of an entry and its stem listed in two classes: how often does PseudonyMed
    as it is, in this run, give the class of the stem?  lexident gives both classes."""
    stem = 0
    for first, second in PAIRS:
        stock, ours = pseudonymed.Recogniser(), lexident.Recogniser()
        for recogniser in (stock, ours):
            recogniser.add(first, "first")
            recogniser.add(second, "second")
        wording = max(first, second, key=len)
        assert [m.text for m in ours.tag(wording)] == [wording]
        assert [c.classes for c in ours.candidates(wording)] == [("first", "second")]
        stem += [c.category for c in stock.candidates(wording)] == [
            "second" if wording == first else "first"]
    return stem


def invented_list() -> tuple[Any, Any, Any, Any, Any, list[str]]:
    """One invented list in five recognisers: PseudonyMed as it is; PseudonyMed with
    lexident's rules, all lists read as one, and for every package and class by itself;
    lexident; and lexident with the entries in the opposite order, from packages of other
    names."""
    stock, as_one, apart = pseudonymed.Recogniser(), AllAsOne(), EachForItself()
    ours, turned = lexident.Recogniser(), lexident.Recogniser()
    listed: list[tuple[str, str, bool | None]] = []
    for _ in range(rng.randint(5, 60)):
        listed.append((entry(), rng.choice(CLASSES), rng.choice((None, None, None, True, False))))
    towns = rng.sample(TOWNS, rng.randint(0, 4))
    for number, (term, cls, exact) in enumerate(listed):
        concept = Entry(term, PACKAGES[number % 3], "", f"{number:03d}", term, TYPE.get(cls, cls),
                        "", "abbreviation" if exact else "synonym")
        stock.add(term, cls, exact)
        apart.add(term, cls, exact, package=concept.system)
        assert as_one.add(term, cls, exact) == ours.add(term, concept.cls, exact, concept), term
    for town in towns:
        stock.add_place(town)
        apart.add_place(town)
        assert as_one.add_place(town) == ours.add_place(town), town
    for town in reversed(towns):
        turned.add_place(town)
    for number, (term, cls, exact) in reversed(list(enumerate(listed))):
        turned.add(term, TYPE.get(cls, cls), exact, Entry(
            term, RENAMED[number % 3], "", f"{number:03d}", term, TYPE.get(cls, cls), "",
            "abbreviation" if exact else "synonym"))
    assert {key: len(found) for key, found in as_one.index.items()} \
        == {key: len(found) for key, found in ours.index.items()} \
        == {key: len(found) for key, found in turned.index.items()}
    assert ours.per_class == turned.per_class
    return stock, as_one, apart, ours, turned, [term for term, _cls, _exact in listed]


def concepts(mentions: list[Any]) -> list[tuple[int, int, list[tuple[Any, ...]]]]:
    """Mentions without the names of their packages: span, and class, code, kind and term
    of every assignment."""
    return [(m.start, m.end, sorted((a.cls, a.code, a.kind, a.term) for a in m.assignments))
            for m in mentions]


def main() -> int:
    print(f"rules: the same {same_rules()} patterns and the same word lists")
    patient = Patient(surname="Zyxwanek", first_name="Quirinus", sex="m",
                      birth_date=dt.date(1900, 1, 1))
    assignment = PseudonymAssignment(patient, "K7Q4MX", secret=bytes(range(32)))
    count = dict.fromkeys(("texts", "theirs", "mentions", "places", "beyond", "several",
                           "overlapping", "nested", "made_way", "unexplained", "not_the_rules",
                           "by_order", "forms", "forms_ours"), 0)
    for _ in range(args.rounds):
        stock, as_one, apart, ours, turned, listed = invented_list()
        count["forms"] += sum(len(found) for found in stock.index.values())
        count["forms_ours"] += sum(len(found) for found in ours.index.values())
        for _ in range(TEXTS_PER_LIST):
            text = document(listed)
            places, titles = given(ours, text)
            people = persons(text, titles)
            mentions = ours.tag(text, people)
            found, inside = tagged(mentions), ours.tag(text, people, nested=True)
            expected = together(apart.places(text), (
                (start, end, (NAME_TITLE,)) for start, end in chains_of(
                    text, apart.titles(text), people)))
            not_the_rules = given(as_one, text) != (places, titles) or expected != found
            by_order = concepts(turned.tag(text, people)) != concepts(mentions) \
                or concepts(turned.tag(text, people, nested=True)) != concepts(inside) \
                or not {(m.start, m.end) for m in mentions} <= {(m.start, m.end) for m in inside}
            theirs = found_by_pseudonymed(text, stock, assignment, people)
            beyond, _more, way, unexplained = beside(theirs, found, several_packages=True)
            count["texts"] += 1
            count["theirs"] += len(theirs)
            count["mentions"] += len(found)
            count["places"] += len(places)
            count["beyond"] += len(beyond)
            count["several"] += sum(len(types) > 1 for _start, _end, types in found)
            count["overlapping"] += overlapping(found)
            count["nested"] += len(inside) - len(mentions)
            count["made_way"] += len(way)
            count["unexplained"] += len(unexplained)
            count["not_the_rules"] += not_the_rules
            count["by_order"] += by_order
            if unexplained or not_the_rules or by_order:
                print(f"FAILS (not given and unexplained: {unexplained}; not what PseudonyMed "
                      f"with lexident's rules gives: {not_the_rules}; otherwise in the opposite "
                      f"order: {by_order}): {text!r}\n  list: {listed}\n  persons: {people}")
    print(f"compared: {count['texts']} texts of {args.rounds} lists (seed {args.seed}); forms "
          f"indexed: PseudonyMed {count['forms']}, lexident {count['forms_ours']}")
    print(f"PseudonyMed: {count['theirs']} hits and chains of titles; lexident: "
          f"{count['mentions']} mentions from tag ({count['places']} places without overlaps "
          f"from candidates)")
    print(f"mentions beyond PseudonyMed's: {count['beyond']}; with more than one class: "
          f"{count['several']}; that overlap another: {count['overlapping']}; more with "
          f"nested: {count['nested']}")
    print(f"of PseudonyMed's, made way: {count['made_way']}; not given and unexplained: "
          f"{count['unexplained']}")
    print(f"texts where lexident is not PseudonyMed with lexident's rules: "
          f"{count['not_the_rules']}")
    print(f"texts where the order of the entries or the names of the packages matter: "
          f"{count['by_order']}")
    print(f"pairs of an entry and its stem in two classes of which PseudonyMed as it is gives "
          f"the class of the stem, with the hash seed "
          f"{os.environ.get('PYTHONHASHSEED', 'of this run')}: {decided_by_hash_seed()} of "
          f"{len(PAIRS)}")
    checked = 0
    for _ in range(20000):
        term = entry()
        assert pseudonymed.hospital_forms(term) == forms.hospital_forms(term), term
        for cls in set(CLASSES):
            for exact in (None, True, False):
                assert pseudonymed._forms_for(term, cls, exact) == forms.forms_for(
                    term, TYPE.get(cls, cls), exact), (term, cls)
        between = "".join(rng.choice(" \t,\n.x") for _ in range(rng.randint(0, 4)))
        assert pseudonymed._adjacent(between) == context.beside(between), repr(between)
        checked += 1
    print(f"forms: the same for {checked} invented entries in every class")
    return 1 if count["unexplained"] + count["not_the_rules"] + count["by_order"] else 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        scratch.cleanup()
    raise SystemExit(code)
