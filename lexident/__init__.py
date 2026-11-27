# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""lexident: finds identifying information in German text and types it.

It stands on lexcor: the packages and their store are the core's, and a result has the
core's shape, mentions with assignments.  The class of an assignment is a type of the GeMTeX
annotation guideline (:mod:`lexident.types`).

    import lexident

    with lexident.open_store("identifiers.sqlite") as store:
        for mention in lexident.tag(text, store):
            print(mention.start, mention.end, [a.cls for a in mention.assignments])

Stage 0.1 finds what lists say, each class with its rule of context, and the registry
numbers of studies.  Nothing is written but into a store a caller opens for writing, and
nothing is printed but by the command line.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import lexcor
from lexcor import Annotation, Assignment, Kind, Mention, Store
from lexcor.annotation import packages_of

from lexident.context import registry_numbers
from lexident.recognise import Candidate, Recogniser, recogniser, recogniser_of, tag, titles
from lexident.types import HOSPITAL_TOWN, TYPES

__version__ = "0.2.3"

__all__ = [
    "HOSPITAL_TOWN", "TYPES", "Annotation", "Assignment", "Candidate", "Kind", "Mention",
    "Recogniser", "annotate", "open_store", "recogniser", "recogniser_of", "registry_numbers",
    "tag", "titles",
]


def open_store(path: str | Path | None = None, readonly: bool = False) -> Store:
    """Open the store at ``path``, or lexident's store in the user's data folder.
    ``readonly`` opens a store that exists without writing anything."""
    return lexcor.open_store(path, library="lexident", readonly=readonly)


def annotate(text: str, store: Store, packages: Iterable[str] | None = None,
             classes: Iterable[str] | None = None, persons: Iterable[tuple[int, int]] = (),
             annotation: Annotation | None = None, nested: bool = False) -> Annotation:
    """Tag a text and give its annotation document: a new one, or the one handed in brought
    up to date.  What a person confirmed, rejected or marked in it stays; only what lexident
    proposed before and nobody has decided is replaced.  The document holds the words that
    were found, and those are someone's data: ``annotation.positions()`` gives places and
    types without any wording, for reports and logs."""
    chosen = None if packages is None else sorted(packages)
    kept = None if classes is None else sorted(set(classes))
    found = tag(text, store, chosen, kept, persons, nested)
    name = f"lexident {__version__}"
    settings = {"packages": chosen or [], "classes": kept or [], "nested": nested}
    return (annotation or Annotation()).update(text, found, name, name,
                                               packages_of(store, chosen), settings)
