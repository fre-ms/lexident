# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""The forms under which an entry goes into the index.  The rules are PseudonyMed's."""

from __future__ import annotations

from lexcor.words import SUFFIXES

from lexident.forms import (
    HOSPITAL_WORDS,
    forms_for,
    hospital_forms,
    norm,
    study_forms,
    title_forms,
    town_forms,
    word_forms,
)
from lexident.types import ID, LOCATION_HOSPITAL, NAME_TITLE, OTHER, PROFESSION


def test_a_hospital_goes_in_by_its_name_and_by_its_main_part() -> None:
    assert hospital_forms("Musterklinik Nord GmbH – Psychiatrische Tagesklinik") == {
        "Musterklinik Nord GmbH – Psychiatrische Tagesklinik", "Musterklinik Nord GmbH",
        "Musterklinik Nord"}
    assert hospital_forms("Klinikum Musterstadt (Standort Aue) gGmbH") == {
        "Klinikum Musterstadt (Standort Aue) gGmbH", "Klinikum Musterstadt (Standort Aue)",
        "Klinikum Musterstadt gGmbH", "Klinikum Musterstadt"}
    assert hospital_forms("Musterstift e. V.") == {"Musterstift e. V."}


def test_a_name_of_generic_words_only_is_no_hospital() -> None:
    assert hospital_forms("Klinik für Geriatrische Rehabilitation") == set()
    assert hospital_forms("Medizinisches Versorgungszentrum der Kinder- und Jugendpsychiatrie") \
        == set()
    assert hospital_forms("Klinik am Musterberg") == {"Klinik am Musterberg"}


def test_a_name_of_one_word_must_say_that_it_is_a_hospital() -> None:
    assert hospital_forms("Nordland") == set()
    assert hospital_forms("Musterstift") == set()
    assert hospital_forms("Bergklinik") == {"Bergklinik"}
    assert hospital_forms("Nordland Heilstätten") == {"Nordland Heilstätten"}


def test_a_town_with_a_hospital_gives_the_short_names_hospitals_go_by() -> None:
    forms = town_forms("Musterstadt (Aue)")
    assert len(forms) == 2 * len(HOSPITAL_WORDS)
    assert forms[0] == "Klinikum Musterstadt (Aue)"
    assert {"Krankenhaus Musterstadt", "Städtisches Klinikum Musterstadt (Aue)",
            "Kantonsspital Musterstadt"} <= set(forms)
    assert len(town_forms("Musterstadt")) == len(HOSPITAL_WORDS)
    assert town_forms("Au") == []  # a name of two letters is none


def test_a_study_goes_in_only_as_an_acronym() -> None:
    for acronym in ("ZEBRA", "LuNa", "POEM3", "ÄRA"):
        assert study_forms(acronym) == {acronym}, acronym
    for word in ("Dekan", "Radix", "AB", "2024"):
        assert study_forms(word) == set(), word


def test_a_title_goes_in_without_the_particles_of_names() -> None:
    for title in ("Dr.", "Dr. med.", "MBA", "Dipl.-Ing.", "Professor"):
        assert title_forms(title) == {title}, title
    for particle in ("zur", "von", "de", "D"):
        assert title_forms(particle) == set(), particle


def test_any_other_entry_goes_in_as_entered_from_three_letters_on() -> None:
    assert word_forms("Sportverein Musterdorf") == {"Sportverein Musterdorf"}
    assert word_forms("Hb") == set() and word_forms("Hb", exact=True) == {"Hb"}
    assert word_forms("H", exact=True) == set()


def test_the_class_decides_the_forms() -> None:
    assert forms_for("Tischler", PROFESSION) == {"Tischler"}
    assert forms_for("Angehörige", PROFESSION) == set()  # rarely the patient's own profession
    assert forms_for("Betreuerin", PROFESSION) == set()
    assert forms_for("Angehörige", OTHER) == {"Angehörige"}
    assert forms_for("Dekan", ID) == set() and forms_for("Dekan", NAME_TITLE) == {"Dekan"}
    assert forms_for("Nordland", LOCATION_HOSPITAL) == set()
    assert forms_for("Nordland", "a class of my own") == {"Nordland"}


def test_the_index_folds_case_and_writes_umlauts_out() -> None:
    assert norm("Ärztin") == "aerztin" and norm("STRASSE") == norm("Straße") == "strasse"
    assert norm("Öl-Fuß") == "oel-fuss" and norm("Übung") == "uebung"


def test_the_endings_are_the_core_s_and_those_of_the_rules() -> None:
    # the rules were tried with these endings; a change in the core must show here
    assert SUFFIXES == ("ern", "en", "es", "er", "em", "e", "n", "s")
