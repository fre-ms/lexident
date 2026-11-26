# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""PseudonyMed's present recognition against GraSCCo_PII_V2: the line lexident may not fall below.

    python pseudonymed_line.py grascco_pii_2_json.zip WORKFOLDER

Run with the Python of a PseudonyMed checkout (its extra ``ner`` installed).  The corpus (Zenodo
15747389, CC BY 4.0) holds 63 invented German discharge letters annotated with the types of
the GeMTeX guideline, as UIMA CAS JSON.  Each letter is analysed twice: without any knowledge
of the patient, and with the name and the date of birth handed over, as PseudonyMed gets them
from an address book.  A place counts as found when hits cover at least half of it.

PseudonyMed's data folder is set to a folder of its own under WORKFOLDER before anything of
it is imported, so that no real pseudonym database is touched.
"""

from __future__ import annotations

import collections
import datetime as dt
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

work = Path(tempfile.mkdtemp(prefix="line", dir=sys.argv[2]))
os.environ.update(PSEUDONYMED_DATENORDNER=str(work / "data"), PSEUDONYMED_SPRACHE="de")
os.environ.pop("PSEUDONYMED_LEXIKON", None)

from pseudonymed.core.model import Patient  # noqa: E402
from pseudonymed.pipeline import PipelineOptions, prepare  # noqa: E402
from pseudonymed.pseudonyms.store import PseudonymStore  # noqa: E402

Gold = list[tuple[int, int, str]]


def read(archive_path: str) -> list[tuple[str, Gold]]:
    """Text and annotations of every letter in the archive."""
    archive = zipfile.ZipFile(archive_path)
    documents = []
    for name in sorted(n for n in archive.namelist() if n.endswith(".json")):
        cas = json.loads(archive.read(name))["%FEATURE_STRUCTURES"]
        text = next(f["sofaString"] for f in cas if f.get("%TYPE") == "uima.cas.Sofa")
        gold = [(f["begin"], f["end"], f.get("kind") or "?") for f in cas
                if f.get("%TYPE") == "webanno.custom.PHI"]
        documents.append((text, gold))
    return documents


def unknown() -> Patient:
    """A patient whose identifiers stand in no letter."""
    return Patient(surname="Zyxwanek", first_name="Quirinus", sex="m",
                   birth_date=dt.date(1900, 1, 1))


def birth_date(text: str, gold: Gold) -> dt.date:
    """The date of birth as the letter's annotation spells it (any of the usual forms)."""
    for a, b, kind in gold:
        if kind != "DATE_BIRTH":
            continue
        dotted = re.search(r"(\d{1,2})[./]\s?(\d{1,2})[./]\s?(\d{4}|\d{2})\b", text[a:b])
        iso = re.search(r"(\d{4})-(\d{2})-(\d{2})", text[a:b])
        try:
            if dotted:
                year = int(dotted.group(3))
                year += 0 if year > 99 else (1900 if year > 30 else 2000)
                return dt.date(year, int(dotted.group(2)), int(dotted.group(1)))
            if iso:
                return dt.date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            continue
    return dt.date(1900, 1, 1)


def known(text: str, gold: Gold) -> Patient:
    """The patient with the name and the date of birth the letter's annotations give."""
    names = [text[a:b].strip() for a, b, kind in gold if kind == "NAME_PATIENT"]
    full = [n for n in names if len(n.split()) >= 2]
    if full:
        parts = max(full, key=len).replace(",", " ").split()
        first, last = " ".join(parts[:-1]), parts[-1]
    elif names:
        first, last = "Unbekannt", collections.Counter(names).most_common(1)[0][0]
    else:
        return unknown()
    return Patient(surname=last, first_name=first, sex="", birth_date=birth_date(text, gold))


def measure(documents: list[tuple[str, Gold]], with_patient: bool) -> tuple[dict, int, dict]:
    """Found places per type, the number of hits, and the hits outside annotated places by rule."""
    per_type: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    outside: dict[str, int] = collections.Counter()
    total = 0
    for i, (text, gold) in enumerate(documents):
        path = work / f"d{i:02d}.txt"
        path.write_text(text, encoding="utf-8")
        patient = known(text, gold) if with_patient else unknown()
        with PseudonymStore(":memory:") as store:
            hits = [(h.start, h.end, h.rule)
                    for h in prepare(path, patient, PipelineOptions(ner=True), store=store).hits]
        total += len(hits)
        for a, b, kind in gold:
            covered = sum(max(0, min(b, e) - max(a, s)) for s, e, _rule in hits)
            per_type[kind][0] += 1
            per_type[kind][1] += covered >= 0.5 * (b - a)
        for s, e, rule in hits:
            if not any(s < b and e > a for a, b, _kind in gold):
                outside[".".join(rule.split(".")[:2])] += 1
    return dict(per_type), total, dict(outside)


if __name__ == "__main__":
    letters = read(sys.argv[1])
    plain, plain_hits, plain_outside = measure(letters, with_patient=False)
    told, told_hits, told_outside = measure(letters, with_patient=True)
    print("| Type | Annotations | Without the patient | Name and date of birth known |")
    print("|---|---:|---:|---:|")
    for kind in sorted(plain, key=lambda k: -plain[k][0]):
        n = plain[kind][0]
        print(f"| `{kind}` | {n} | {100 * plain[kind][1] / n:.0f} % "
              f"| {100 * told[kind][1] / n:.0f} % |")
    for label, result, hits, outside in (("without the patient", plain, plain_hits, plain_outside),
                                         ("name and date of birth known", told, told_hits,
                                          told_outside)):
        n = sum(v[0] for v in result.values())
        found = sum(v[1] for v in result.values())
        print(f"\n{label}: {found} of {n} found; {hits} hits, {sum(outside.values())} of them "
              f"outside annotated places {sorted(outside.items(), key=lambda kv: -kv[1])[:6]}")
