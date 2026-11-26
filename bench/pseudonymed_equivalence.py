# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Does lexident find what PseudonyMed's identifier step finds?  It has to find all of it,
and what it finds beyond that has to come from the one rule it has of its own: every listed
spelling of an entry is looked for, where PseudonyMed looks for the first of two.

    PYTHONPATH=LEXCOR:LEXIDENT PSEUDONYMED/.venv/bin/python pseudonymed_equivalence.py \
        [--entries [--every N [--first K]]] [--work FOLDER] [--show] [FOLDER...]

Run with the Python of a PseudonyMed checkout, with the checkouts of lexcor and lexident on
the path.  The texts are the ``.txt`` files of each folder and of what is below it, and the
letters of archives of UIMA CAS JSON (``.zip``) that lie in it, the form GraSCCo_PII_V2
comes in.  Letters name few hospitals and professions and hardly a study, so ``--entries``
adds texts made of the entries themselves: each entry in the spellings a text may use
(capitals, endings, umlauts written out, words on two lines), in a sentence that carries
the cue of every class, and as listed in sentences with one cue or none.  These texts
exist in memory only.  With all entries of PseudonyMed's lexicon they are some 37 million
characters and take a recogniser eleven minutes, because the name of a hospital begins like
thousands of others; ``--every N`` takes every N-th entry, beginning with the K-th
(``--first K``), so that N runs side by side cover them all.

Who takes part:

1. **PseudonyMed as it is** builds its own recogniser from the lexicon it brings (hospitals,
   occupations, studies, titles), in a database of its own in a temporary folder.
2. **lexident** builds its recogniser from a lexcor store in that folder, into which the
   very same rows were written as packages, one per class, none to be passed on.  The class
   of a concept is the GeMTeX type of PseudonyMed's class; the towns of the hospitals are
   concepts of the class ``hospital-town``; the concepts are numbered in the order in which
   PseudonyMed reads its rows.
3. **lexident again**, from a second store in which the concepts are numbered the other way
   round, so that the entries come in the opposite order.
4. **PseudonyMed with lexident's rule** (``pseudonymed_rule.py``): its own recogniser with
   two things changed, how it tells one form from another (every listed spelling is a form)
   and the order in which it tries the forms of a token (the token as it stands, then its
   stems, where PseudonyMed goes by the order of a set, which changes from run to run).

What is checked on every text, for the hits (``candidates(text)``) and for the titles
(``candidates(text, title=True)``), each a start, an end and a type:

- lexident gives exactly what PseudonyMed with lexident's rule gives.  So whatever lexident
  does otherwise than PseudonyMed as it is comes from this rule and from nothing else.
- lexident gives the same whichever way round its entries come.
- Every hit and title of PseudonyMed as it is, lexident gives too.  What it gives beyond
  them is listed and counted.  A hit of PseudonyMed that lexident does not give must have
  made way for one in another spelling: a hit beyond PseudonyMed's lies on it, or, for a
  profession, one before it took its cue.

Any other difference fails the run.  A registry number that PseudonyMed's ``candidates``
give twice (a EudraCT label before a number of the newer EU CT form; its pipeline drops the
second) counts once, as lexident gives it.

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
parser.add_argument("--first", type=int, default=0, metavar="K",
                    help="with --every: beginning with the K-th entry (0 to N-1)")
parser.add_argument("--work", type=Path, help="where the temporary folder is made")
parser.add_argument("--show", action="store_true", help="print the wording of the hits listed")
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
from lexident.types import HOSPITAL_TOWN  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pseudonymed_rule import TYPE, WithEverySpelling, beside, given  # noqa: E402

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


def with_rule(rows: list[Row]) -> WithEverySpelling:
    """PseudonyMed's recogniser with lexident's rule, filled as PseudonyMed fills its own:
    the rows in their order, then the towns of the hospitals in theirs."""
    recogniser = WithEverySpelling()
    towns = set()
    for term, category, extra in rows:
        recogniser.add(term, category)
        if category == pseudonymed.CATEGORY_HOSPITAL:
            towns.add(pseudonymed._place_from(extra))
    for town in sorted(towns - {""}):
        recogniser.add_place(town)
    return recogniser


def packages(rows: list[Row], turned: bool = False) -> tuple[list[lexcor.Package], int]:
    """PseudonyMed's rows (term, class, addition) as packages, one per class, and how many
    towns with a hospital they name.  A concept's code is the number of its row, counted
    from the last row when ``turned``."""
    concepts: dict[str, list[lexcor.Concept]] = collections.defaultdict(list)
    towns = set()
    for number, (term, category, extra) in enumerate(rows):
        code = f"{len(rows) - 1 - number if turned else number:06d}"
        concepts[category].append(lexcor.Concept(
            code, term, TYPE.get(category, category), terms=[lexcor.Term(term)]))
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


def lexident_from(rows: list[Row], file: Path, turned: bool = False) -> tuple[Any, float]:
    """lexident's recogniser from a store with the rows as packages, and the time it took
    to build once the store was written."""
    with lexident.open_store(file) as store:
        for package in packages(rows, turned)[0]:
            store.add_package(package)
        begun = time.perf_counter()
        return lexident.recogniser(store), time.perf_counter() - begun


def forms(recogniser: Any) -> int:
    return sum(len(found) for found in recogniser.index.values())


def main() -> int:
    begun = time.perf_counter()
    with pseudonymed.IdentifierTable() as table:
        rows = list(table.connection.execute(
            f"SELECT begriff, klasse, zusatz FROM lexikon WHERE {pseudonymed._VISIBLE}"))
        theirs = pseudonymed._recogniser_from(table.connection)
    built_theirs = time.perf_counter() - begun
    ruled = with_rule(rows)
    ours, built_ours = lexident_from(rows, work / "lexident.sqlite")
    turned, _built = lexident_from(rows, work / "turned.sqlite", turned=True)
    listed, towns = packages(rows)
    pairs = len({(term, category) for term, category, _extra in rows})
    print(f"rows: {len(rows)} in {len(listed)} packages ({pairs} pairs of term and class), "
          f"{towns} towns with a hospital")
    print(f"forms indexed: PseudonyMed {forms(theirs)}, lexident {forms(ours)} "
          f"({forms(ours) - forms(theirs)} more: spellings PseudonyMed does not look for)")
    print(f"entries with a form in the index: lexident {ours.count} "
          f"({', '.join(f'{kind} {n}' for kind, n in sorted(ours.per_class.items()))}); "
          f"PseudonyMed counts the {theirs.count} that brought a new form")
    print(f"built in: PseudonyMed {built_theirs:.1f} s (with loading its lexicon), lexident "
          f"{built_ours:.1f} s (after writing the store)")
    same_index = forms(ruled) == forms(ours) == forms(turned) and ours.per_class == turned.per_class
    if not same_index:
        print(f"THE INDEXES DIFFER: PseudonyMed with lexident's rule has {forms(ruled)} forms, "
              f"lexident {forms(ours)} and {forms(turned)}; entries {ours.per_class} and "
              f"{turned.per_class}")

    documents = []
    for folder in args.folders:
        found = texts(folder)
        print(f"texts: {len(found)} in {folder}")
        documents += found
    if args.entries:
        chosen = rows[args.first::args.every]
        found = made_of(chosen)
        print(f"texts: {len(found)} made of {len(chosen)} entries")
        documents += found
    count: collections.Counter[str] = collections.Counter()
    more: collections.Counter[str] = collections.Counter()
    seconds = [0.0, 0.0]
    told = time.perf_counter()
    for number, (name, text) in enumerate(documents):
        if time.perf_counter() - told > 60:
            told = time.perf_counter()
            print(f"... {number} of {len(documents)} texts", file=sys.stderr)
        begun = time.perf_counter()
        hits_theirs, titles_theirs = given(theirs, text)
        seconds[0] += time.perf_counter() - begun
        begun = time.perf_counter()
        hits_ours, titles_ours = given(ours, text)
        seconds[1] += time.perf_counter() - begun
        beyond, way, unexplained = (
            part_of_hits + part_of_titles for part_of_hits, part_of_titles
            in zip(beside(hits_theirs, hits_ours), beside(titles_theirs, titles_ours),
                   strict=True))
        count.update(characters=len(text), hits=len(hits_theirs), titles=len(titles_theirs),
                     hits_ours=len(hits_ours), titles_ours=len(titles_ours),
                     made_way=len(way), unexplained=len(unexplained), with_more=bool(beyond))
        more.update(kind for _start, _end, kind in beyond)
        lines = [("beyond PseudonyMed", hit) for hit in beyond]
        lines += [("made way", hit) for hit in way]
        lines += [("NOT GIVEN, UNEXPLAINED", hit) for hit in unexplained]
        if given(ruled, text) != (hits_ours, titles_ours):
            count["not_the_rule"] += 1
            lines.append(("NOT WHAT PSEUDONYMED WITH THE RULE GIVES", (0, 0, "")))
        if given(turned, text) != (hits_ours, titles_ours):
            count["by_order"] += 1
            lines.append(("OTHERWISE WITH THE ENTRIES THE OTHER WAY ROUND", (0, 0, "")))
        if lines:
            print(f"{name}:")
            for label, (start, end, kind) in lines:
                wording = f" {text[start:end]!r}" if args.show and end else ""
                print(f"  {label}: {start}-{end} {kind}{wording}" if end else f"  {label}")
    print(f"compared: {len(documents)} texts, {count['characters']} characters")
    print(f"PseudonyMed: {count['hits']} hits and {count['titles']} titles; lexident: "
          f"{count['hits_ours']} hits and {count['titles_ours']} titles")
    print(f"beyond PseudonyMed: {sum(more.values())} in {count['with_more']} texts"
          + (f" ({', '.join(f'{kind} {n}' for kind, n in sorted(more.items()))})" if more else ""))
    print(f"of PseudonyMed's, made way for a hit in another spelling: {count['made_way']}; "
          f"not given and unexplained: {count['unexplained']}")
    print(f"texts where lexident is not PseudonyMed with lexident's rule: {count['not_the_rule']}")
    print(f"texts where the order of the entries matters: {count['by_order']}")
    print(f"time for all texts: PseudonyMed {seconds[0]:.2f} s, lexident {seconds[1]:.2f} s")
    failed = count["unexplained"] + count["not_the_rule"] + count["by_order"]
    return 0 if same_index and not failed and documents else 1


if __name__ == "__main__":
    try:
        code = main()
    finally:
        scratch.cleanup()
    raise SystemExit(code)
