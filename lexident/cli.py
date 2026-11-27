# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""The command line: the core's, under lexident's name, with lexident's store and rules.

    lexident packages list
    lexident packages import FILE [--url URL] [--version V] [--title T] [--redistributable]
    lexident packages export PACKAGE FILE [--own-use]
    lexident packages remove PACKAGE
    lexident tag FILE [--package PACKAGE]... [--class TYPE]... [--nested] [--annotation FILE]

``lexident tag`` finds what the lists say, each class by its rule of context, and the
registry numbers of studies.  Every package and class answers for itself, so mentions may
overlap; ``--nested`` asks for the shorter entries of a package and class inside its longer
ones as well.  It finds no titles: they count only beside persons, and those a program
hands over (:func:`lexident.tag` with ``persons``).  Everything else, the languages and
``--json`` included, is as :mod:`lexcor.cli` says.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from lexcor.cli import main as run
from lexcor.recognise import Mention
from lexcor.store import Store

from lexident.recognise import tag


def _tag(text: str, store: Store, packages: Iterable[str] | None,
         classes: Iterable[str] | None, nested: bool) -> list[Mention]:
    return tag(text, store, packages, classes, nested=nested)


def main(arguments: Sequence[str] | None = None) -> int:
    """Run one command; returns the exit code."""
    from lexident import __version__

    return run(arguments, program="lexident", library="lexident", tagger=_tag,
               version=__version__)


if __name__ == "__main__":
    raise SystemExit(main())
