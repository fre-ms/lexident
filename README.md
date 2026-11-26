<!-- SPDX-FileCopyrightText: 2026 fre.ms -->
<!-- SPDX-License-Identifier: MIT -->

# lexident

Finds identifying information in German clinical text (names, dates, places, hospitals, occupations, numbers,
contact details) and says of which type each is, for a person to check. It does not replace anything: what
becomes a pseudonym and what may stay is for the program that calls it.

It stands on lexcor, the core it shares with lexterm, and adds its packages, its
rules of context, its patterns and its types, which are those of the GeMTeX annotation guideline.

The project is at the design stage: there is no library here yet. What it describes exists today inside
PseudonyMed and is to move here in stages; the [design](docs/design.md) says how. A first measurement says
where PseudonyMed stands today on letters annotated by people: the
[report](reports/Vergleichslinie%20PseudonyMed.md) (in German) and the script in [bench/](bench/).

## Licence

MIT. Packages carry the licence of their source.
