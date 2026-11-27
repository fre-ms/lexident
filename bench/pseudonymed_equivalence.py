# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Does lexident find what PseudonyMed's identifier step finds?  It has to find all of it,
and what it finds beyond that has to come from the rules it has of its own: every listed
spelling of an entry is looked for, a place has every class that counts there, and every
package and class answers for itself (``pseudonymed_rule.py`` says them in full).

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
   round and the packages are named so that they come in the opposite order too.
4. **PseudonyMed with lexident's rules**, twice: all lists read as one, with every listed
   spelling and every class at a place, and one recogniser for every package and class,
   none knowing of the others.

What is checked on every text, a place being a start, an end and its types:

- lexident's ``candidates`` (places that do not overlap, and the titles) give exactly what
  PseudonyMed with lexident's rules gives when it reads all lists as one, and lexident's
  ``tag`` (mentions that may overlap) gives exactly what its recognisers for every package
  and class give together.  So whatever lexident does otherwise than PseudonyMed as it is
  comes from these rules and from nothing else.
- lexident's ``tag`` gives the same whichever way round its entries and its packages come.
- Every hit of PseudonyMed as it is, ``tag`` gives too: a mention with the same span that
  has PseudonyMed's type among its types; and every title of PseudonyMed is among the
  titles of ``candidates``.  The mentions and titles beyond them are listed and counted;
  the mentions with more than one class and the mentions that overlap another are counted.
  A hit of PseudonyMed that lexident does not give must have made way: a mention with
  another span lies on it, or, for a profession, a profession PseudonyMed does not give
  took the cue before it.

Any other difference fails the run.  A registry number that PseudonyMed's ``candidates``
give twice (a EudraCT label before a number of the newer EU CT form; its pipeline drops the
second) counts once, as lexident gives it.

PseudonyMed's data folder is set to the temporary folder before anything of it is imported,
so that no real pseudonym database is opened.  Without ``--show`` the output names places
and types only, never the wording of a text; with it, the mentions with more than one class
are listed as well.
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
os.environ.update(PSEUDONYMED_DATENORDNER=str(work / "pseudonymed"), PSEUDONYMED_SPRACHE="de",
                  LEXCOR_DATA=str(work / "lexcor"))  # nothing of the user's is to be opened
for variable in ("PSEUDONYMED_LEXIKON", "ANONYMED_LEXIKON", "ANONYMED_DATENORDNER"):
    os.environ.pop(variable, None)

import lexcor  # noqa: E402
from lexcor.words import TRANSLITERATION  # noqa: E402
from pseudonymed.detection import identifiers as pseudonymed  # noqa: E402

import lexident  # noqa: E402
from lexident.types import HOSPITAL_TOWN  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pseudonymed_rule import (  # noqa: E402
    TYPE,
    AllAsOne,
    EachForItself,
    beside,
    given,
    overlapping,
    tagged,
)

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


def with_rules(rows: list[Row]) -> tuple[AllAsOne, EachForItself]:
    """PseudonyMed's recogniser with lexident's rules, filled as PseudonyMed fills its own
    (the rows in their order, then the towns of the hospitals in theirs): once with all
    lists read as one, once with a recogniser for every package, which here is every class."""
    as_one, apart = AllAsOne(), EachForItself()
    towns = set()
    for term, category, extra in rows:
        as_one.add(term, category)
        apart.add(term, category, package=category)
        if category == pseudonymed.CATEGORY_HOSPITAL:
            towns.add(pseudonymed._place_from(extra))
    for town in sorted(towns - {""}):
        as_one.add_place(town)
        apart.add_place(town, package=pseudonymed.CATEGORY_HOSPITAL)
    return as_one, apart


def packages(rows: list[Row], turned: bool = False) -> tuple[list[lexcor.Package], int]:
    """PseudonyMed's rows (term, class, addition) as packages, one per class, and how many
    towns with a hospital they name.  A concept's code is the number of its row.  When
    ``turned``, the rows are counted from the last one and the packages are named so that
    the last comes first."""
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
    kept = sorted((category, listed) for category, listed in concepts.items() if listed)
    names = [f"urn:x-bench:pseudonymed:{len(kept) - n if turned else n}:{category}"
             for n, (category, _listed) in enumerate(kept)]
    return [lexcor.Package(url=name, version="bench", title=f"PseudonyMed: {category}",
                           redistributable=False, concepts=listed,
                           copyright="From PseudonyMed's lexicon; licences as its README names.")
            for name, (category, listed) in zip(names, kept, strict=True)], len(towns)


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
    as_one, apart = with_rules(rows)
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
    same_index = forms(as_one) == forms(ours) == forms(turned) \
        and ours.per_class == turned.per_class
    if not same_index:
        print(f"THE INDEXES DIFFER: PseudonyMed with lexident's rules has {forms(as_one)} forms, "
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
    types_beyond: collections.Counter[str] = collections.Counter()
    types_together: collections.Counter[str] = collections.Counter()
    seconds = [0.0, 0.0, 0.0]
    told = time.perf_counter()
    for number, (name, text) in enumerate(documents):
        if time.perf_counter() - told > 60:
            told = time.perf_counter()
            print(f"... {number} of {len(documents)} texts", file=sys.stderr)
        begun = time.perf_counter()
        hits_theirs, titles_theirs = given(theirs, text)
        seconds[0] += time.perf_counter() - begun
        begun = time.perf_counter()
        places, titles_ours = given(ours, text)
        seconds[1] += time.perf_counter() - begun
        begun = time.perf_counter()
        mentions = tagged(ours.tag(text))
        seconds[2] += time.perf_counter() - begun
        beyond, more, way, unexplained = (
            of_hits + of_titles for of_hits, of_titles
            in zip(beside(hits_theirs, mentions), beside(titles_theirs, titles_ours),
                   strict=True))
        several = [place for place in mentions if len(place[2]) > 1]
        count.update(characters=len(text), hits=len(hits_theirs), titles=len(titles_theirs),
                     places=len(places), mentions=len(mentions), titles_ours=len(titles_ours),
                     beyond=len(beyond), with_beyond=bool(beyond), more=len(more),
                     several=len(several), with_several=bool(several),
                     overlapping=overlapping(mentions), made_way=len(way),
                     unexplained=len(unexplained))
        types_beyond.update("+".join(types) for _start, _end, types in beyond)
        types_together.update("+".join(types) for _start, _end, types in several)
        lines = [("beyond PseudonyMed", place) for place in beyond]
        lines += [("made way", place) for place in way]
        lines += [("NOT GIVEN, UNEXPLAINED", place) for place in unexplained]
        if args.show:
            lines += [("several classes", place) for place in several]
        if given(as_one, text) != (places, titles_ours) or apart.places(text) != mentions:
            count["not_the_rules"] += 1
            lines.append(("NOT WHAT PSEUDONYMED WITH LEXIDENT'S RULES GIVES", (0, 0, ())))
        if tagged(turned.tag(text)) != mentions:
            count["by_order"] += 1
            lines.append(("OTHERWISE WITH ENTRIES AND PACKAGES THE OTHER WAY ROUND", (0, 0, ())))
        if lines:
            print(f"{name}:")
            for label, (start, end, types) in sorted(lines, key=lambda line: line[1][:2]):
                wording = f" {text[start:end]!r}" if args.show and end else ""
                print(f"  {label}: {start}-{end} {'+'.join(types)}{wording}" if end
                      else f"  {label}")

    def counted(kinds: collections.Counter[str]) -> str:
        listed = ", ".join(f"{kind} {n}" for kind, n in sorted(kinds.items()))
        return f" ({listed})" if kinds else ""

    print(f"compared: {len(documents)} texts, {count['characters']} characters")
    print(f"PseudonyMed: {count['hits']} hits and {count['titles']} titles; lexident: "
          f"{count['mentions']} mentions from tag ({count['places']} places without overlaps "
          f"from candidates) and {count['titles_ours']} titles")
    print(f"mentions and titles beyond PseudonyMed's: {count['beyond']} in "
          f"{count['with_beyond']} texts{counted(types_beyond)}")
    print(f"mentions with more than one class: {count['several']} in {count['with_several']} "
          f"texts{counted(types_together)}; {count['more']} of them are hits of PseudonyMed")
    print(f"mentions that overlap another: {count['overlapping']}")
    print(f"of PseudonyMed's, made way: {count['made_way']}; not given and unexplained: "
          f"{count['unexplained']}")
    print(f"texts where lexident is not PseudonyMed with lexident's rules: "
          f"{count['not_the_rules']}")
    print(f"texts where the order of entries and packages matters: {count['by_order']}")
    print(f"time for all texts: PseudonyMed {seconds[0]:.2f} s, lexident {seconds[1]:.2f} s "
          f"for candidates and {seconds[2]:.2f} s for tag")
    failed = count["unexplained"] + count["not_the_rules"] + count["by_order"]
    return 0 if same_index and not failed and documents else 1


if __name__ == "__main__":
    try:
        code = main()
    finally:
        scratch.cleanup()
    raise SystemExit(code)
