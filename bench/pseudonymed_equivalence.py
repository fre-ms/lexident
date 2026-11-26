# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Does lexident find what PseudonyMed's identifier step finds?  Stage 0.1 is a port, so the
answer has to be: exactly the same, on every text.

    PYTHONPATH=LEXCOR:LEXIDENT PSEUDONYMED/.venv/bin/python pseudonymed_equivalence.py \
        [--entries [--every N]] [--work FOLDER] [--show] [FOLDER...]

Run with the Python of a PseudonyMed checkout, with the checkouts of lexcor and lexident on
the path.  The texts are the ``.txt`` files of each folder and of what is below it, and the
letters of archives of UIMA CAS JSON (``.zip``) that lie in it, the form GraSCCo_PII_V2
comes in.  Letters name few hospitals and professions and hardly a study, so ``--entries``
adds texts made of the entries themselves: each entry in the spellings a text may use
(capitals, endings, umlauts written out, words on two lines), in a sentence that carries
the cue of every class, and as listed in sentences with one cue or none.  These texts
exist in memory only.  With all entries of PseudonyMed's lexicon they are some 37 million
characters and take both recognisers eleven minutes each, because the name of a hospital
begins like thousands of others; ``--every N`` takes every N-th entry.

What is compared:

1. PseudonyMed builds its own recogniser from the lexicon it brings (hospitals, occupations,
   studies, titles), in a database of its own in a temporary folder.
2. The very same rows are written into a lexcor store in that folder as packages, one per
   class, none to be passed on.  The class of a concept is the GeMTeX type of PseudonyMed's
   class; the towns of the hospitals are concepts of the class ``hospital-town``.
3. lexident builds its recogniser from that store.
4. For every text, both give their hits (``candidates(text)``) and their titles
   (``candidates(text, title=True)``): start, end and type must be the same.

The concepts are numbered in the order in which PseudonyMed reads its rows.  That order
matters to both: of two entries of one class whose forms are the same words in another
spelling, the first decides which spelling is looked for.  Numbered the other way round,
a title is missed in 13 of the 375 texts of GraSCCo, GraSCCo_PII_V2 and Mantra.

Two differences are meant and would show as differences
(``pseudonymed_differential.py`` shows both on invented lists):

- Where a EudraCT label stands before a number of the newer EU CT form, PseudonyMed's
  ``candidates`` give the number twice (its pipeline drops the second), lexident gives it
  once.
- Where entries of two classes match the same words, one as written and one by its stem,
  PseudonyMed's answer changes from run to run, lexident's does not.

PseudonyMed's data folder is set to the temporary folder before anything of it is imported,
so that no real pseudonym database is opened.  Without ``--show`` the output names places
and types only, never the wording of a text.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
parser.add_argument("folders", nargs="*", type=Path, help="folders of texts")
parser.add_argument("--entries", action="store_true",
                    help="compare on texts made of the entries themselves as well")
parser.add_argument("--every", type=int, default=1, metavar="N",
                    help="with --entries: of every N-th entry only")
parser.add_argument("--work", type=Path, help="where the temporary folder is made")
parser.add_argument("--show", action="store_true", help="print the wording of differing hits")
args = parser.parse_args()
if not args.folders and not args.entries:
    parser.error("no texts: give folders, or --entries")

scratch = tempfile.TemporaryDirectory(prefix="equivalence", dir=args.work)
work = Path(scratch.name)
os.environ.update(PSEUDONYMED_DATENORDNER=str(work / "pseudonymed"), PSEUDONYMED_SPRACHE="de")
for variable in ("PSEUDONYMED_LEXIKON", "ANONYMED_LEXIKON", "ANONYMED_DATENORDNER"):
    os.environ.pop(variable, None)

import lexcor  # noqa: E402
from lexcor.words import TRANSLITERATION  # noqa: E402
from pseudonymed.detection import identifiers as pseudonymed  # noqa: E402

import lexident  # noqa: E402
from lexident.types import (  # noqa: E402
    HOSPITAL_TOWN,
    ID,
    LOCATION_HOSPITAL,
    NAME_TITLE,
    OTHER,
    PROFESSION,
)

TYPE = {pseudonymed.CATEGORY_HOSPITAL: LOCATION_HOSPITAL,
        pseudonymed.CATEGORY_PROFESSION: PROFESSION, pseudonymed.CATEGORY_STUDY: ID,
        pseudonymed.CATEGORY_TITLE: NAME_TITLE, pseudonymed.CATEGORY_OTHER: OTHER}
Hits = list[tuple[int, int, str]]
Row = tuple[str, str, str]  # term, PseudonyMed's class, its addition in JSON
# a sentence with the cue of every class, and sentences with one cue or none
CUES = "Er arbeitet als {0}, Teilnahme an der Studie."
PLAIN = ("Herr {0} kam zur Kontrolle.", "Der {0} hat angerufen.", "Sie ist {0} von Beruf.",
         "Aufnahme der {0}-Kohorte.", "Er war {0}.", "{0} Hans Meier, {0}, bat um Rückruf.",
         "Sozialanamnese:\nverheiratet, zwei Kinder, {0}, Nichtraucher.\n\nBefund:\n{0} o. B.")
ROWS_PER_TEXT = 500


def texts(folder: Path) -> list[tuple[str, str]]:
    """Name and wording of every text of a folder: the ``.txt`` files in it and below it,
    and the letters of the archives of UIMA CAS JSON in it."""
    found = [(str(path), path.read_text(encoding="utf-8", errors="replace"))
             for path in sorted(folder.rglob("*.txt"))]
    for path in sorted(folder.glob("*.zip")):
        with zipfile.ZipFile(path) as archive:
            for name in sorted(n for n in archive.namelist() if n.endswith(".json")):
                structures = json.loads(archive.read(name)).get("%FEATURE_STRUCTURES", [])
                found += [(f"{path}:{name}", f["sofaString"]) for f in structures
                          if f.get("%TYPE") == "uima.cas.Sofa" and f.get("sofaString")]
    return found


def spellings(term: str) -> list[str]:
    """An entry as a text may spell it: as listed, in capitals and small letters, with an
    ending, with umlauts written out, on two lines, cut by an empty line, without its full
    stops, hyphens or closing bracket, and in parts (its first and last words, what stands
    before a dash, without an addition in brackets)."""
    words = term.split()
    return list(dict.fromkeys((
        term, term.upper(), term.lower(), term.capitalize(), term + "s", term + "en",
        term.translate(TRANSLITERATION), term.replace(" ", "\n", 1),
        term.replace(" ", "\n\n", 1), term.replace(" ", " - ", 1), term.replace("-", " "),
        term.replace(".", ""), term.rstrip(".)"), " ".join(words[:2]), " ".join(words[-2:]),
        re.split(r"\s+[–—-]\s+", term)[0], re.sub(r"\s*\([^)]*\)", "", term))))


def made_of(rows: list[Row]) -> list[tuple[str, str]]:
    """Texts made of the entries themselves, five hundred entries to a text."""
    found = []
    for first in range(0, len(rows), ROWS_PER_TEXT):
        lines = []
        for term, category, extra in rows[first:first + ROWS_PER_TEXT]:
            lines += [CUES.format(spelling) for spelling in spellings(term)]
            lines += [sentence.format(term) for sentence in PLAIN]
            town = pseudonymed._place_from(extra) if category == pseudonymed.CATEGORY_HOSPITAL \
                else ""
            if town:
                lines.append(f"Verlegt ins Klinikum {town}, Bericht des Kreiskrankenhauses "
                             f"{town.upper()} und der Uniklinik {town.lower()}.")
            lines.append("")
        found.append((f"entries {first} to {first + ROWS_PER_TEXT - 1}", "\n".join(lines)))
    return found


def packages(rows: list[Row]) -> tuple[list[lexcor.Package], int]:
    """PseudonyMed's rows (term, class, addition) as packages, one per class, and how many
    towns with a hospital they name.  A concept's code is the number of its row."""
    concepts: dict[str, list[lexcor.Concept]] = collections.defaultdict(list)
    towns = set()
    for number, (term, category, extra) in enumerate(rows):
        concepts[category].append(lexcor.Concept(
            f"{number:06d}", term, TYPE.get(category, category), terms=[lexcor.Term(term)]))
        if category == pseudonymed.CATEGORY_HOSPITAL:
            towns.add(pseudonymed._place_from(extra))
    towns.discard("")
    concepts[pseudonymed.CATEGORY_HOSPITAL] += [
        lexcor.Concept(f"town:{town}", town, HOSPITAL_TOWN, terms=[lexcor.Term(town)])
        for town in sorted(towns)]
    return [lexcor.Package(url=f"urn:x-bench:pseudonymed:{category}", version="bench",
                           title=f"PseudonyMed: {category}", redistributable=False,
                           copyright="From PseudonyMed's lexicon; licences as its README names.",
                           concepts=listed)
            for category, listed in sorted(concepts.items()) if listed], len(towns)


def measured(recogniser: Any, text: str) -> tuple[Hits, Hits, float]:
    """Hits and titles of one recogniser on one text as (start, end, type), and the time."""
    begun = time.perf_counter()
    found = recogniser.candidates(text), recogniser.candidates(text, title=True)
    taken = time.perf_counter() - begun
    if isinstance(recogniser, pseudonymed.Recogniser):
        hits, titles = ([(c.start, c.end, TYPE.get(c.category, c.category)) for c in part]
                        for part in found)
    else:
        hits, titles = ([(c.start, c.end, c.cls) for c in part] for part in found)
    return hits, titles, taken


def main() -> int:
    begun = time.perf_counter()
    with pseudonymed.IdentifierTable() as table:
        rows = list(table.connection.execute(
            f"SELECT begriff, klasse, zusatz FROM lexikon WHERE {pseudonymed._VISIBLE}"))
        theirs = pseudonymed._recogniser_from(table.connection)
    built_theirs = time.perf_counter() - begun
    listed, towns = packages(rows)
    begun = time.perf_counter()
    with lexident.open_store(work / "lexident.sqlite") as store:
        for package in listed:
            store.add_package(package)
        stored = time.perf_counter() - begun
        begun = time.perf_counter()
        ours = lexident.recogniser(store)
        built_ours = time.perf_counter() - begun
    pairs = len({(term, category) for term, category, _extra in rows})
    print(f"rows: {len(rows)} in {len(listed)} packages ({pairs} pairs of term and class), "
          f"{towns} towns with a hospital")
    taken_in = {TYPE.get(c, c): n for c, n in theirs.per_class.items()}
    forms = (sum(len(v) for v in theirs.index.values()), sum(len(v) for v in ours.index.values()))
    print(f"entries taken in: PseudonyMed {theirs.count}, lexident {ours.count}; "
          f"forms indexed: PseudonyMed {forms[0]}, lexident {forms[1]}")
    print(f"built in: PseudonyMed {built_theirs:.1f} s (with loading its lexicon), lexident "
          f"{built_ours:.1f} s (after {stored:.1f} s for writing the store)")
    same_index = taken_in == ours.per_class and forms[0] == forms[1]
    if not same_index:
        print(f"THE INDEXES DIFFER: per type {taken_in} and {ours.per_class}")

    documents = []
    for folder in args.folders:
        found = texts(folder)
        print(f"texts: {len(found)} in {folder}")
        documents += found
    if args.entries:
        found = made_of(rows[::args.every])
        print(f"texts: {len(found)} made of {len(rows[::args.every])} entries")
        documents += found
    totals: collections.Counter[str] = collections.Counter()
    per_type: collections.Counter[str] = collections.Counter()
    seconds = [0.0, 0.0]
    differing = []
    told = time.perf_counter()
    for number, (name, text) in enumerate(documents):
        if time.perf_counter() - told > 60:
            told = time.perf_counter()
            print(f"... {number} of {len(documents)} texts", file=sys.stderr)
        hits_theirs, titles_theirs, taken = measured(theirs, text)
        seconds[0] += taken
        hits_ours, titles_ours, taken = measured(ours, text)
        seconds[1] += taken
        totals.update(characters=len(text), hits=len(hits_theirs), titles=len(titles_theirs))
        per_type.update(kind for _a, _b, kind in hits_theirs + titles_theirs)
        if (hits_theirs, titles_theirs) != (hits_ours, titles_ours):
            only_theirs = sorted(set(hits_theirs + titles_theirs) - set(hits_ours + titles_ours))
            only_ours = sorted(set(hits_ours + titles_ours) - set(hits_theirs + titles_theirs))
            differing.append(name)
            print(f"DIFFERS: {name}")
            for label, spans in (("only PseudonyMed", only_theirs), ("only lexident", only_ours)):
                for start, end, kind in spans:
                    wording = f" {text[start:end]!r}" if args.show else ""
                    print(f"  {label}: {start}-{end} {kind}{wording}")
            if not only_theirs and not only_ours:
                print("  the same hits in another order or number")
    print(f"compared: {len(documents)} texts, {totals['characters']} characters, "
          f"{totals['hits']} hits and {totals['titles']} titles "
          f"({', '.join(f'{kind} {n}' for kind, n in sorted(per_type.items()))})")
    print(f"time for all texts: PseudonyMed {seconds[0]:.2f} s, lexident {seconds[1]:.2f} s")
    print(f"differing texts: {len(differing)}")
    return 0 if same_index and not differing and documents else 1


if __name__ == "__main__":
    try:
        code = main()
    finally:
        scratch.cleanup()
    raise SystemExit(code)
