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

from pathlib import Path

import lexcor
from lexcor import Assignment, Kind, Mention, Store

from lexident.context import registry_numbers
from lexident.recognise import Candidate, Recogniser, recogniser, recogniser_of, tag, titles
from lexident.types import HOSPITAL_TOWN, TYPES

__version__ = "0.1.0"

__all__ = [
    "HOSPITAL_TOWN", "TYPES", "Assignment", "Candidate", "Kind", "Mention", "Recogniser",
    "open_store", "recogniser", "recogniser_of", "registry_numbers", "tag", "titles",
]


def open_store(path: str | Path | None = None, readonly: bool = False) -> Store:
    """Open the store at ``path``, or lexident's store in the user's data folder.
    ``readonly`` opens a store that exists without writing anything."""
    return lexcor.open_store(path, library="lexident", readonly=readonly)
