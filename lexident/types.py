# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""The types of identifying information.

They are those of the GeMTeX annotation guideline for de-identification (2nd version,
September 2025, doi:10.5281/zenodo.15747389), so that a result can be compared with corpora
annotated by it (design, section 3).  The class of a concept in a package is one of them, or
a class of the user's own.

Four types have a rule of context (design, section 5.1): ``LOCATION_HOSPITAL``,
``PROFESSION``, ``ID`` and ``NAME_TITLE``.  Every other class, a user's own included, is
matched wherever it stands.

One class is no type: a concept of the class ``hospital-town`` is a town that has a
hospital.  It is never tagged itself.  It forms the short names hospitals go by ("Klinikum"
with the town), and a hit through such a name is a ``LOCATION_HOSPITAL``.
"""

from __future__ import annotations

LOCATION_HOSPITAL = "LOCATION_HOSPITAL"
PROFESSION = "PROFESSION"
ID = "ID"
NAME_TITLE = "NAME_TITLE"
OTHER = "OTHER"
HOSPITAL_TOWN = "hospital-town"

TYPES = (
    "NAME_PATIENT", "NAME_RELATIVE", "NAME_DOCTOR", "NAME_EXT", NAME_TITLE, "NAME_USERNAME",
    "DATE_BIRTH", "DATE_DEATH", "DATE", "AGE",
    "LOCATION_STREET", "LOCATION_CITY", "LOCATION_ZIP", "LOCATION_COUNTRY", "LOCATION_STATE",
    LOCATION_HOSPITAL, "LOCATION_ORGANIZATION", "LOCATION_OTHER",
    ID,
    "CONTACT_PHONE", "CONTACT_FAX", "CONTACT_EMAIL", "CONTACT_URL",
    PROFESSION, OTHER,
)
# classes whose entries are matched in nothing but their registered spelling
REGISTERED_SPELLING = frozenset({NAME_TITLE, ID})
