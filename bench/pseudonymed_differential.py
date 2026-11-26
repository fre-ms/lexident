# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""lexident against PseudonyMed's identifier step on invented lists and invented texts: the
second check, beside ``pseudonymed_equivalence.py``.  No list of PseudonyMed is read.

    PYTHONPATH=LEXCOR:LEXIDENT PSEUDONYMED/.venv/bin/python pseudonymed_differential.py \
        [--rounds N] [--seed S] [--work FOLDER]

Run with the Python of a PseudonyMed checkout.  What is checked:

1. The patterns and word lists of the rules: they must be the same, character for character.
2. In every round a list is invented (up to sixty entries of one to four words in six
   classes, with capitals, endings, brackets and full stops in odd places, and some towns)
   and forty texts are made of the entries, of cues, of registry numbers and of gaps of
   every kind.  For the hits, the titles and the chains of titles beside persons
   (PseudonyMed's ``find_titles``, lexident's ``titles``):

   - lexident gives exactly what PseudonyMed gives with lexident's rules in place of its
     own (``pseudonymed_rule.py`` says the three rules and holds that recogniser);
   - lexident gives the same mentions, concepts included, when it takes the entries in
     the opposite order;
   - everything PseudonyMed gives by its own rule for spellings, lexident gives too; what
     lexident gives beyond that is counted, and what it does not give must have made way
     for a hit in another spelling.

   Any other difference fails the run.
3. The forms of twenty thousand invented entries in every class.

How often PseudonyMed as it is decides between two classes by the hash seed of the run
(``PYTHONHASHSEED``) is counted and printed, for the invented texts and for eight pairs of
an entry and its stem made on purpose.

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
                  PSEUDONYMED_SPRACHE="de")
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
from pseudonymed_rule import TYPE, Fixed, Hits, WithEverySpelling, beside, given  # noqa: E402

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
# an entry and its stem, to be listed in two classes: which class gets the entry's wording?
PAIRS = (("Musters", "Muster"), ("Muster", "Musters"), ("Tischlern", "Tischler"),
         ("Heimen", "Heim"), ("Bauern", "Bauer"), ("Zentrums", "Zentrum"), ("Kure", "Kur"),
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


def persons(text: str, titles: Hits) -> list[tuple[int, int]]:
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


def chains(text: str, recogniser: Any, assignment: Any, people: list[tuple[int, int]],
           hits: Hits) -> Hits:
    """The chains of titles PseudonyMed's ``find_titles`` gives beside these persons, the
    persons and the hits being what is there already."""
    existing = [Hit(page=0, start=a, end=b, text=text[a:b], kind=Kind.NAME, rule="ner.person",
                    pseudonym="Person ABCDEF") for a, b in people]
    existing += [Hit(page=0, start=a, end=b, text=text[a:b], kind=Kind.IDENTIFIER,
                     rule="identifikator.x", pseudonym="[X ABCDEF]") for a, b, _type in hits]
    return [(hit.start, hit.end, NAME_TITLE)
            for hit in pseudonymed.find_titles(text_page(text), recogniser, assignment, existing)]


def decided_by_hash_seed() -> int:
    """Of the pairs of an entry and its stem listed in two classes: how many does PseudonyMed
    as it is, in this run, give to another class than the one that lists the wording?"""
    other = 0
    for first, second in PAIRS:
        fixed, stock, ours = Fixed(), pseudonymed.Recogniser(), lexident.Recogniser()
        for recogniser in (fixed, stock, ours):
            recogniser.add(first, "first")
            recogniser.add(second, "second")
        wording = max(first, second, key=len)
        expected = "first" if wording == first else "second"
        assert [c.category for c in fixed.candidates(wording)] == [expected]
        assert [c.cls for c in ours.candidates(wording)] == [expected]
        other += [c.category for c in stock.candidates(wording)] != [expected]
    return other


def invented_list() -> tuple[Any, Any, Any, Any, Any, list[str]]:
    """One invented list in five recognisers: PseudonyMed as it is, with the choice between
    classes fixed, and with every spelling as well; lexident, and lexident with the entries
    in the opposite order.  The entries are numbered as they come, so that lexident ranks
    them as PseudonyMed's lists do."""
    stock, fixed, ruled = pseudonymed.Recogniser(), Fixed(), WithEverySpelling()
    ours, turned = lexident.Recogniser(), lexident.Recogniser()
    listed: list[tuple[str, str, bool | None]] = []
    for _ in range(rng.randint(5, 60)):
        listed.append((entry(), rng.choice(CLASSES), rng.choice((None, None, None, True, False))))
    towns = rng.sample(TOWNS, rng.randint(0, 4))
    entries = [Entry(term, "urn:x-bench:invented", "", f"{number:03d}", term, TYPE.get(cls, cls),
                     "", "abbreviation" if exact else "synonym")
               for number, (term, cls, exact) in enumerate(listed)]
    for (term, cls, exact), concept in zip(listed, entries, strict=True):
        stock.add(term, cls, exact)
        fixed.add(term, cls, exact)
        assert ruled.add(term, cls, exact) == ours.add(term, concept.cls, exact, concept), term
    for town in towns:
        stock.add_place(town)
        fixed.add_place(town)
        assert ruled.add_place(town) == ours.add_place(town), town
    for town in reversed(towns):
        turned.add_place(town)
    for (term, _cls, exact), concept in reversed(list(zip(listed, entries, strict=True))):
        turned.add(term, concept.cls, exact, concept)
    assert {key: len(found) for key, found in ruled.index.items()} \
        == {key: len(found) for key, found in ours.index.items()} \
        == {key: len(found) for key, found in turned.index.items()}
    assert ours.per_class == turned.per_class
    return stock, fixed, ruled, ours, turned, [term for term, _cls, _exact in listed]


def main() -> int:
    print(f"rules: the same {same_rules()} patterns and the same word lists")
    patient = Patient(surname="Zyxwanek", first_name="Quirinus", sex="m",
                      birth_date=dt.date(1900, 1, 1))
    assignment = PseudonymAssignment(patient, "K7Q4MX", secret=bytes(range(32)))
    count = dict.fromkeys(("texts", "hits", "titles", "chains", "ours", "beyond", "made_way",
                           "unexplained", "not_the_rule", "by_order", "given_twice",
                           "by_hash_seed", "forms", "forms_ours"), 0)
    for _ in range(args.rounds):
        stock, fixed, ruled, ours, turned, listed = invented_list()
        count["forms"] += sum(len(found) for found in fixed.index.values())
        count["forms_ours"] += sum(len(found) for found in ours.index.values())
        for _ in range(TEXTS_PER_LIST):
            text = document(listed)
            hits, titles = given(fixed, text)
            hits_ours, titles_ours = given(ours, text)
            people = persons(text, titles_ours)
            taken = [(start, end) for start, end, _type in hits_ours]
            chains_ours = [(m.start, m.end, NAME_TITLE) for m in lexident.titles(
                text, ours.candidates(text, title=True), people, taken)]
            mentions = ours.tag(text, people)
            assert [(m.start, m.end) for m in mentions] == sorted(
                taken + [(start, end) for start, end, _type in chains_ours])
            chains_theirs = chains(text, fixed, assignment, people, hits)
            more_hits, way_hits, lost_hits = beside(hits, hits_ours)
            more_titles, way_titles, lost_titles = beside(titles, titles_ours)
            more_chains, way_chains, lost_chains = beside(chains_theirs, chains_ours, more_hits)
            unexplained = lost_hits + lost_titles + lost_chains
            hits_ruled, titles_ruled = given(ruled, text)
            not_the_rule = (hits_ruled, titles_ruled, chains(
                text, ruled, assignment, people, hits_ruled)) != (hits_ours, titles_ours,
                                                                  chains_ours)
            by_order = turned.tag(text, people) != mentions or given(turned, text) != (
                hits_ours, titles_ours)
            count["texts"] += 1
            count["hits"] += len(hits)
            count["titles"] += len(titles)
            count["chains"] += len(chains_theirs)
            count["ours"] += len(hits_ours) + len(titles_ours) + len(chains_ours)
            count["beyond"] += len(more_hits) + len(more_titles) + len(more_chains)
            count["made_way"] += len(way_hits) + len(way_titles) + len(way_chains)
            count["unexplained"] += len(unexplained)
            count["not_the_rule"] += not_the_rule
            count["by_order"] += by_order
            count["given_twice"] += len(fixed.candidates(text)) - len(hits)
            count["by_hash_seed"] += given(stock, text) != (hits, titles)
            if unexplained or not_the_rule or by_order:
                print(f"FAILS (not given and unexplained: {unexplained}; not what PseudonyMed "
                      f"with lexident's rules gives: {not_the_rule}; otherwise in the opposite "
                      f"order: {by_order}): {text!r}\n  list: {listed}")
    theirs = count["hits"] + count["titles"] + count["chains"]
    print(f"compared: {count['texts']} texts of {args.rounds} lists (seed {args.seed}); forms "
          f"indexed: PseudonyMed {count['forms']}, lexident {count['forms_ours']}")
    print(f"PseudonyMed: {count['hits']} hits, {count['titles']} titles, {count['chains']} "
          f"chains of titles ({theirs}); lexident: {count['ours']}")
    print(f"beyond PseudonyMed: {count['beyond']}; of PseudonyMed's, made way for a hit in "
          f"another spelling: {count['made_way']}; not given and unexplained: "
          f"{count['unexplained']}")
    print(f"texts where lexident is not PseudonyMed with lexident's rules: "
          f"{count['not_the_rule']}")
    print(f"texts where the order of the entries matters: {count['by_order']}")
    print(f"registry numbers PseudonyMed's candidates give twice: {count['given_twice']}")
    print(f"decided otherwise by PseudonyMed as it is, with the hash seed "
          f"{os.environ.get('PYTHONHASHSEED', 'of this run')}: {count['by_hash_seed']} texts, "
          f"{decided_by_hash_seed()} of {len(PAIRS)} pairs of an entry and its stem")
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
    return 1 if count["unexplained"] + count["not_the_rule"] + count["by_order"] else 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        scratch.cleanup()
    raise SystemExit(code)
