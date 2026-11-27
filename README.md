<!-- SPDX-FileCopyrightText: 2026 fre.ms -->
<!-- SPDX-License-Identifier: MIT -->

# lexident

Finds identifying information in German clinical text (names, dates, places, hospitals, occupations, numbers,
contact details) and says of which type each is, for a person to check. It does not replace anything: what
becomes a pseudonym and what may stay is for the program that calls it.

It stands on lexcor, the core it shares with lexterm, and adds its packages, its
rules of context, its patterns and its types, which are those of the GeMTeX annotation guideline.

The project is at its first stage (0.1). The [design](docs/design.md) says what is to be built and in which
order. What is here is the recognition of PseudonyMed's step "Identifikatoren", as a library:

- **lists with their rules of context**: a hospital (`LOCATION_HOSPITAL`) by its official name, by its main
  part, and as "Klinikum", "Krankenhaus" and the like with a town that has a hospital; a profession
  (`PROFESSION`) only next to a cue ("arbeitet als", "von Beruf") or in the paragraph of the social history,
  never after a form of address; a study (`ID`) by its acronym in the registered spelling and with a word for
  study in the same line; a title (`NAME_TITLE`) only directly beside a person the caller found; every other
  class, a user's own included, wherever it stands;
- **every listed spelling**: where two entries of a class have the same words in another spelling ("Dipl.-Med."
  and "Dipl.-med."), each is looked for, and what is found does not depend on the order of the entries;
- **every class and every package at once**: what stands at the same words is one mention with an assignment
  for every class whose rule of context holds there and for every package that lists the words, so that it
  maps to one FHIR CodeableConcept with several codings. No class and no package stands back for another:
  each answers for itself, and where one knows a shorter wording inside the longer one of another ("Klinikum"
  as an entry of the user's own inside the hospital "Klinikum Nord"), both are mentions and overlap. Within one
  package and class the longest entry is the mention; `nested=True` gives the shorter ones inside it as well.
  A program that replaces what it finds takes `Recogniser.candidates`, places that do not overlap;
- **registry numbers** of studies (NCT, DRKS, ISRCTN, EU CT, EudraCT behind its label), found by their form;
- a result in the core's shape: mentions with assignments, the class of an assignment being the type;
- the annotation document of the core (`lexident.annotate`, `lexident tag FILE --annotation FILE`): what was
  found and what a person decided, in one JSON file beside the text; `annotation.positions()` gives places and
  types without any wording, for reports and logs;
- a command line: `lexident packages list|import|export|remove`, `lexident tag FILE [--nested] [--annotation
  FILE]`, with `--json` and `--language de|en`. Every run chooses its lists (`--package`, `--without`), the
  annotation document records exactly what it applied (each list with its version and the fingerprints of its
  content and of the user's changes to it), and `--repeat` runs again as recorded or says which list is no
  longer the same. `lexident packages window` shows the lists with a box to tick for the runs that follow
  (PySide6, the extra `lexcor[window]`).

What is not here yet: dates, ages, contact details and numbers behind a label (0.2), the patient as a package
(0.3), names nobody listed (0.4).

**No lists are bundled in 0.1.** The lists PseudonyMed carries (hospitals, occupations, studies, titles) stay
there for now: the licence of each is checked again when it moves. lexident recognises with the packages a
caller puts into a store.

```python
import lexident
from lexcor import Concept, Package

with lexident.open_store("identifiers.sqlite") as store:
    store.add_package(Package(url="https://example.org/CodeSystem/invented", concepts=[
        Concept("H1", "Musterklinik Nord GmbH", "LOCATION_HOSPITAL"),
        Concept("T1", "Musterstadt", "hospital-town"),  # a town that has a hospital
        Concept("P1", "Tischler", "PROFESSION"),
    ]))
    text = "Herr Tischler arbeitet als Tischler. Verlegt aus der Musterklinik Nord ins Klinikum Musterstadt."
    for mention in lexident.tag(text, store):
        print(mention.start, mention.text, [(a.cls, a.code, a.kind.value) for a in mention.assignments])
    # 27 Tischler [('PROFESSION', 'P1', 'as written')]
    # 53 Musterklinik Nord [('LOCATION_HOSPITAL', 'H1', 'as written')]
    # 75 Klinikum Musterstadt [('LOCATION_HOSPITAL', 'T1', 'as written')]
```

Titles need the persons a caller found, as spans: `lexident.tag(text, store, persons=[(5, 13)])`. A package can
also be a CSV file with the columns `term`, `code`, `display`, `class` (`lexident packages import list.csv`).
Places are code points.

As a library inside another program lexident keeps what lexcor keeps: no network, nothing printed but by the
command line, nothing written but into a store a caller opened for writing (`open_store(path, readonly=True)`
writes nothing), nothing loaded at import, and the same result for the same input.

It needs Python 3.12 or later and lexcor, nothing else. Tests: `pytest`; checks: `ruff check .` and `mypy`.

The recogniser was written in PseudonyMed. lexident finds what PseudonyMed finds and, by rules of its own,
more: PseudonyMed looks for the first of two spellings, gives a place one class and reads all its lists as one;
lexident looks for every spelling, gives a place every class that counts there and lets every package and
class answer for itself. That lexident is PseudonyMed with four rules changed and nothing else is checked by
[`bench/pseudonymed_equivalence.py`](bench/pseudonymed_equivalence.py) with PseudonyMed's own lists and by
[`bench/pseudonymed_differential.py`](bench/pseudonymed_differential.py) with invented ones;
[`bench/pseudonymed_rule.py`](bench/pseudonymed_rule.py) says the four rules. Where PseudonyMed stands today on
letters annotated by people, the line no stage may fall below, says the
[report](reports/Vergleichslinie%20PseudonyMed.md) (in German) with the script beside it in [bench/](bench/).

## Licence

MIT. Packages carry the licence of their source.
