# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Recognition: each class by its rule of context, the kinds of match, and what a mention
says.  The cases of the rules are those of PseudonyMed's tests, with invented entries."""

from __future__ import annotations

import itertools
import random
from pathlib import Path
from typing import Any

import lexcor
from lexcor import Concept, Entry, Package, Store, Term

import lexident
from lexident import Kind, Recogniser, recogniser, recogniser_of, tag, titles
from lexident.types import (
    HOSPITAL_TOWN,
    ID,
    LOCATION_HOSPITAL,
    NAME_TITLE,
    OTHER,
    PROFESSION,
)

URL = "https://example.org/CodeSystem/invented"


def listing(*entries: tuple[str, str]) -> Recogniser:
    found = Recogniser()
    for term, cls in entries:
        found.add(term, cls)
    return found


def found(recogniser: Recogniser, text: str) -> list[tuple[str, str]]:
    """The places of a text with their classes, several joined by a plus sign."""
    return [(text[c.start:c.end], "+".join(c.classes)) for c in recogniser.candidates(text)]


def entry(term: str, code: str, cls: str, kind: str = "synonym", system: str = URL) -> Entry:
    return Entry(term, system, "3", code, term, cls, "de", kind)


def at(text: str, word: str) -> tuple[int, int]:
    start = text.index(word)
    return start, start + len(word)


def invented() -> Package:
    return Package(url=URL, version="3", title="Invented", concepts=[
        Concept("H1", "Musterklinik Nord GmbH", LOCATION_HOSPITAL),
        Concept("T1", "Musterstadt", HOSPITAL_TOWN),
        Concept("P1", "Tischler", PROFESSION, terms=[Term("Tischlerin")]),
        Concept("S1", "ZEBRA", ID),
        Concept("A1", "Dr. med.", NAME_TITLE),
        Concept("C1", "Sportverein Musterdorf", "club"),
        Concept("L1", "Hämoglobin", "laboratory", terms=[Term("Hb", "", "abbreviation")]),
    ])


LETTER = ("Frau Dr. med. Erika Beispiel arbeitet als Tischlerin und ist im Sportverein Musterdorf."
          " Verlegt aus der Musterklinik Nord ins Krankenhaus Musterstadt. ZEBRA-Studie,"
          " NCT01234567. Hb und HB unauffällig.")


# -- the rules of context --------------------------------------------------------------------------
def test_a_hospital_is_found_by_its_name_its_main_part_and_with_its_town() -> None:
    hospitals = listing(("Musterklinik Nord GmbH – Psychiatrische Tagesklinik", LOCATION_HOSPITAL),
                        ("Klinik für Geriatrische Rehabilitation", LOCATION_HOSPITAL),
                        ("Nordland Heilstätten", LOCATION_HOSPITAL))
    assert hospitals.add_place("Musterstadt (Aue)") == 40
    text = ("Verlegung aus der Musterklinik Nord, später ins Klinikum Musterstadt (Aue) und in die"
            " Klinik für Geriatrische Rehabilitation; das Nordland ist schön. Bericht des"
            " Klinikums Musterstadt.")
    assert found(hospitals, text) == [("Musterklinik Nord", LOCATION_HOSPITAL),
                                      ("Klinikum Musterstadt (Aue)", LOCATION_HOSPITAL),
                                      ("Klinikums Musterstadt", LOCATION_HOSPITAL)]
    assert found(hospitals, "Klinikum musterstadt") == []  # a name keeps its capital
    assert hospitals.per_class == {LOCATION_HOSPITAL: 2} and hospitals.count == 2


def test_a_profession_is_found_only_in_its_context() -> None:
    professions = listing(("Tischler", PROFESSION), ("Arzthelferin", PROFESSION),
                          ("Hausarzt", PROFESSION), ("Bauer", PROFESSION), ("Koch", PROFESSION),
                          ("Angehörige", PROFESSION))
    for sentence in ("Er arbeitet seit 2010 als Tischler.", "Er ist gelernter Tischler.",
                     "Er ist Tischler.", "Er ist Tischler von Beruf.", "Beruf: Tischler",
                     "Er war zuletzt als Tischler tätig.",
                     "Sozialanamnese:\nverheiratet, zwei Kinder, Tischler, Nichtraucher."):
        assert found(professions, sentence) == [("Tischler", PROFESSION)], sentence
    for sentence in ("Der Tischler hat angerufen.", "Herr Bauer ist seit Jahren tätig.",
                     "Herr Koch kam zur Kontrolle.", "Der Arbeitgeber und Angehörige wissen es.",
                     "Sozialanamnese:\nverheiratet.\nBefund:\nDer Tischler war da."):
        assert found(professions, sentence) == [], sentence
    # the first profession after a cue takes it
    assert found(professions, "Sie arbeitet als Arzthelferin beim Hausarzt.") == [
        ("Arzthelferin", PROFESSION)]


def test_a_study_is_found_by_its_acronym_with_a_cue_and_by_its_registry_number() -> None:
    studies = listing(("ZEBRA", ID), ("LuNa", ID), ("Dekan", ID))
    assert "dekan" not in studies.index  # a plain word is no acronym
    assert found(studies, "Teilnahme an der ZEBRA-Studie (NCT01234567).") == [
        ("ZEBRA", ID), ("NCT01234567", ID)]
    assert found(studies, "Die Studie LuNa läuft.") == [("LuNa", ID)]
    assert found(studies, "Sie braucht ZEBRA und zebra.") == []
    assert found(studies, "Die Studien Zebra, LUNA und Lunas laufen.") == []  # as registered
    assert found(studies, "Registriert unter DRKS00012345, EudraCT-Nr. 2019-001234-56 und"
                          " EU CT 2023-501234-12-00.") == [
        ("DRKS00012345", ID), ("2019-001234-56", ID), ("2023-501234-12-00", ID)]
    assert found(studies, "Laborwert 2019-001234-56 ohne Bezeichnung") == []
    assert found(Recogniser(registry_numbers=False), "Studie NCT01234567") == []


def test_titles_count_only_beside_a_person() -> None:
    listed = listing(("Prof.", NAME_TITLE), ("Dr. med.", NAME_TITLE), ("Dipl.-Ing.", NAME_TITLE),
                     ("MBA", NAME_TITLE), ("zur", NAME_TITLE))
    assert "zur" not in listed.index
    text = "Prof. Dr. med. Hans Meier, Dipl.-Ing., MBA, bat zur Kontrolle. Dr. med. allein."
    mentions = listed.tag(text, [at(text, "Hans Meier")])
    assert [m.text for m in mentions] == ["Prof. Dr. med.", "Dipl.-Ing., MBA"]
    assert [[(a.cls, a.term) for a in m.assignments] for m in mentions] == [
        [(NAME_TITLE, "Prof."), (NAME_TITLE, "Dr. med.")],
        [(NAME_TITLE, "Dipl.-Ing."), (NAME_TITLE, "MBA")]]
    assert listed.tag(text) == [] and found(listed, text) == []
    assert [text[c.start:c.end] for c in listed.candidates(text, title=True)] == [
        "Prof.", "Dr. med.", "Dipl.-Ing.", "MBA", "Dr. med."]


def test_every_other_class_is_found_wherever_it_stands() -> None:
    listed = listing(("Sportverein Musterdorf", OTHER), ("Musterwerk AG", "employer"),
                     ("Tischler", "a class of my own"))
    text = "Der Tischler vom Musterwerk AG turnt im Sportverein Musterdorf."
    assert found(listed, text) == [("Tischler", "a class of my own"),
                                   ("Musterwerk AG", "employer"),
                                   ("Sportverein Musterdorf", OTHER)]
    assert listed.per_class == {OTHER: 1, "employer": 1, "a class of my own": 1}


# -- matching --------------------------------------------------------------------------------------
def test_the_longest_entry_wins_and_hits_do_not_overlap() -> None:
    listed = listing(("Musterklinik", OTHER), ("Musterklinik Nord", OTHER),
                     ("Nord Apotheke", OTHER))
    assert found(listed, "Musterklinik Nord Apotheke, Musterklinik") == [
        ("Musterklinik Nord", OTHER), ("Musterklinik", OTHER)]


def test_case_umlauts_and_endings() -> None:
    listed = listing(("Musterklinik Süd", OTHER), ("heim", OTHER), ("Bau", OTHER))
    kinds = {m.text: m.assignments[0].kind
             for m in listed.tag("MUSTERKLINIK SÜD, Musterklinik Sued, der Musterklinik Süds und"
                                 " musterklinik süd. Heim, Heime, heims. Bau, Baus.")}
    assert kinds == {"MUSTERKLINIK SÜD": Kind.AS_WRITTEN, "Musterklinik Sued": Kind.VARIANT,
                     "Musterklinik Süds": Kind.INFLECTED, "Heim": Kind.AS_WRITTEN,
                     "Heime": Kind.INFLECTED, "heims": Kind.INFLECTED, "Bau": Kind.AS_WRITTEN}


def test_the_words_of_an_entry_may_be_parted_by_a_line_break_not_by_an_empty_line() -> None:
    listed = listing(("Sportverein Musterdorf", OTHER), ("Dr. med.", OTHER))
    for text in ("Sportverein\nMusterdorf", "Sportverein - Musterdorf", "Sportverein, Musterdorf",
                 "Sportverein  /  Musterdorf"):
        assert found(listed, text) == [(text, OTHER)], text
    for text in ("Sportverein\n\nMusterdorf", "Sportverein und Musterdorf",
                 "Sportverein ....... Musterdorf"):
        assert found(listed, text) == [], text
    # the full stop an entry ends with belongs to the hit where it stands
    assert found(listed, "Dr. med. Dr med") == [("Dr. med.", OTHER), ("Dr med", OTHER)]
    assert found(listed, "Sportverein (Musterdorf)") == [("Sportverein (Musterdorf", OTHER)]


def test_what_a_package_calls_an_abbreviation_is_matched_only_as_written() -> None:
    plain, short = Recogniser(), Recogniser()
    plain.add("Krea", "laboratory")
    short.add("Krea", "laboratory", exact=True)
    short.add("Hb", "laboratory", exact=True)
    text = "Krea normal, KREA und Kreas nicht, Hb auch."
    assert [t for t, _cls in found(plain, text)] == ["Krea", "KREA", "Kreas"]
    assert [t for t, _cls in found(short, text)] == ["Krea", "Hb"]
    assert plain.add("Hb", "laboratory") == 0  # too short to be matched in any spelling


# -- every listed spelling -------------------------------------------------------------------------
def test_two_acronyms_that_differ_in_case_only_are_both_looked_for() -> None:
    for entries in ((("ZEBRA", ID), ("ZeBrA", ID)), (("ZeBrA", ID), ("ZEBRA", ID))):
        studies = listing(*entries)
        assert studies.per_class == {ID: 2}
        assert found(studies, "Studie ZEBRA, Studie ZeBrA, Studie Zebra, Studie ZEBRa") == [
            ("ZEBRA", ID), ("ZeBrA", ID)]
    studies = recogniser_of([entry("ZEBRA", "S1", ID), entry("ZeBrA", "S2", ID)])
    assert [[a.code for a in m.assignments] for m in studies.tag("Studien ZeBrA und ZEBRA")] \
        == [["S2"], ["S1"]]


def test_two_titles_that_differ_in_case_are_both_looked_for() -> None:
    text = "Dipl.-Med. Erika Beispiel und Dipl.-med. Hans Meier, nicht DIPL.-MED. Otto Muster"
    people = [at(text, name) for name in ("Erika Beispiel", "Hans Meier", "Otto Muster")]
    for entries in ((("Dipl.-Med.", NAME_TITLE), ("Dipl.-med.", NAME_TITLE)),
                    (("Dipl.-med.", NAME_TITLE), ("Dipl.-Med.", NAME_TITLE))):
        mentions = listing(*entries).tag(text, people)
        assert [(m.text, [a.term for a in m.assignments]) for m in mentions] == [
            ("Dipl.-Med.", ["Dipl.-Med."]), ("Dipl.-med.", ["Dipl.-med."])]


def test_an_entry_without_a_capital_is_found_beside_one_with_it() -> None:
    text = "im Musterwerk und im musterwerk"
    for entries in ([entry("Musterwerk", "W1", OTHER), entry("musterwerk", "W2", OTHER)],
                    [entry("musterwerk", "W2", OTHER), entry("Musterwerk", "W1", OTHER)]):
        listed = recogniser_of(entries)
        assert listed.per_class == {OTHER: 2}
        # one mention for a place, each concept once: both list "Musterwerk", one "musterwerk"
        assert [(m.text, [a.code for a in m.assignments]) for m in listed.tag(text)] == [
            ("Musterwerk", ["W1", "W2"]), ("musterwerk", ["W2"])]
    one = recogniser_of([entry("musterwerk", "W1", OTHER), entry("Musterwerk", "W1", OTHER)])
    assert [(m.text, [(a.code, a.term) for a in m.assignments]) for m in one.tag(text)] == [
        ("Musterwerk", [("W1", "Musterwerk")]), ("musterwerk", [("W1", "musterwerk")])]


def test_a_closing_full_stop_is_a_spelling_of_its_own() -> None:
    for entries in ([entry("Dr. med.", "D1", OTHER), entry("Dr med", "D2", OTHER)],
                    [entry("Dr med", "D2", OTHER), entry("Dr. med.", "D1", OTHER)]):
        mentions = recogniser_of(entries).tag("Dr. med. und Dr med und Dr. med")
        # the entry with the full stop takes it where it stands; without it, both are meant
        assert [(m.text, [a.code for a in m.assignments]) for m in mentions] == [
            ("Dr. med.", ["D1"]), ("Dr med", ["D1", "D2"]), ("Dr. med", ["D1", "D2"])]


def test_entries_that_match_the_very_same_texts_are_one_form() -> None:
    listed = Recogniser()
    assert listed.add("Köchin Nord", OTHER) == 1
    assert listed.add("Koechin NORD", OTHER) == 0  # the same words, the same capitals
    assert listed.add("köchin Nord", OTHER) == 1  # no capital on the first word
    assert listed.add("Köchin Nord.", OTHER) == 1  # a closing full stop
    assert listed.add("Köchin Nord", OTHER, exact=True) == 1  # this spelling and no other
    assert listed.add("Köchin Nord", "another class") == 1
    assert listed.per_class == {OTHER: 5, "another class": 1} and listed.count == 6
    assert sum(len(forms) for forms in listed.index.values()) == 5


def test_the_order_of_the_entries_does_not_matter() -> None:
    entries = [
        entry("ZEBRA", "S1", ID), entry("ZeBrA", "S2", ID), entry("ZEBRA", "S3", ID),
        entry("Dr. med.", "A1", NAME_TITLE), entry("Dr. Med.", "A2", NAME_TITLE),
        entry("Dr med", "A3", NAME_TITLE), entry("Musterwerk", "W1", OTHER),
        entry("musterwerk", "W2", OTHER), entry("Musterwerks", "W3", "employer"),
        entry("Tischler", "P1", PROFESSION), entry("TISCHLER", "S4", ID),
        entry("Klinikum Musterstadt gGmbH", "H1", LOCATION_HOSPITAL),
        entry("Klinikum Musterstadt (Aue)", "H2", LOCATION_HOSPITAL),
        entry("Musterstadt", "T1", HOSPITAL_TOWN), entry("Musterstadt (Aue)", "T2", HOSPITAL_TOWN),
        entry("Krankenhaus Musterstadt", "C1", OTHER), entry("Hb", "L1", OTHER, "abbreviation"),
        entry("HB", "L2", OTHER, "abbreviation"), entry("Köchin", "K1", OTHER),
        entry("Koechin", "K2", OTHER)]
    text = ("Dr. med. Erika Beispiel, Dr med, arbeitet als TISCHLER im Musterwerk (Studie TISCHLER,"
            " Studie ZeBrA, Studie ZEBRA). Dr. Med. Hans Meier vom musterwerk, den Musterwerks,"
            " kam aus dem Klinikum Musterstadt (Aue) ins Krankenhaus Musterstadt und ins Klinikum"
            " Musterstadt. Hb, HB und hb; Köchin, Koechin, KOECHINNEN.")
    people = [at(text, "Erika Beispiel"), at(text, "Hans Meier")]
    straight = recogniser_of(entries)
    mentions = straight.tag(text, people)
    assert len(mentions) == 17 and all(m.assignments for m in mentions)
    chosen = {(m.text, m.start): [a.code for a in m.assignments] for m in mentions}
    assert chosen["TISCHLER", text.index("TISCHLER")] == ["P1", "S4"]  # a profession and a study
    assert chosen["TISCHLER", text.rindex("TISCHLER")] == ["S4"]  # no cue for a profession here
    assert chosen["Musterwerks", text.index("Musterwerks")] == ["W1", "W2", "W3"]  # two classes
    assert chosen["Krankenhaus Musterstadt", text.index("Krankenhaus")] == ["C1", "T1", "T2"]
    assert chosen["Klinikum Musterstadt", text.rindex("Klinikum")] == ["H1", "H2"]
    assert (straight.count, sum(len(forms) for forms in straight.index.values())) == (18, 55)
    orders = [entries[::-1], entries[7:] + entries[:7], sorted(entries, key=lambda e: e.term),
              entries[1::2] + entries[::2]]
    for other in orders:
        turned = recogniser_of(other)
        assert turned.tag(text, people) == mentions
        assert turned.candidates(text) == straight.candidates(text)
        assert turned.candidates(text, title=True) == straight.candidates(text, title=True)
        assert (turned.per_class, turned.count) == (straight.per_class, straight.count)
        assert sorted(turned.index) == sorted(straight.index)


# -- what a mention says ---------------------------------------------------------------------------
def test_a_mention_names_every_concept_that_lists_its_words() -> None:
    studies = recogniser_of([entry("ZEBRA", "S2", ID), entry("ZEBRA", "S1", ID),
                             entry("ZeBrA", "S3", ID)])
    mention, = studies.tag("Teilnahme an der Studie ZEBRA")
    assert [(a.system, a.version, a.code, a.display, a.cls, a.kind, a.term)
            for a in mention.assignments] == [
        (URL, "3", "S1", "ZEBRA", ID, Kind.AS_WRITTEN, "ZEBRA"),
        (URL, "3", "S2", "ZEBRA", ID, Kind.AS_WRITTEN, "ZEBRA")]


def test_a_better_kind_shuts_out_a_worse_one() -> None:
    listed = recogniser_of([entry("Muster", "M1", OTHER), entry("Mustern", "M2", OTHER)])
    assert [[(a.code, a.kind) for a in m.assignments] for m in listed.tag("Mustern, Musters")] \
        == [[("M2", Kind.AS_WRITTEN)], [("M1", Kind.INFLECTED)]]


def test_a_listed_hospital_shuts_out_the_town_it_stands_in() -> None:
    hospitals = recogniser_of([entry("Musterstadt", "T1", HOSPITAL_TOWN),
                               entry("Klinikum Musterstadt gGmbH", "H1", LOCATION_HOSPITAL)])
    text = "Vom Klinikum Musterstadt ins Krankenhaus Musterstadt, nicht nach Musterstadt."
    named, by_town = hospitals.tag(text)
    assert (named.text, [(a.code, a.cls, a.term) for a in named.assignments]) == (
        "Klinikum Musterstadt", [("H1", LOCATION_HOSPITAL, "Klinikum Musterstadt gGmbH")])
    assert (by_town.text, [(a.code, a.cls, a.term) for a in by_town.assignments]) == (
        "Krankenhaus Musterstadt", [("T1", LOCATION_HOSPITAL, "Musterstadt")])
    assert HOSPITAL_TOWN not in hospitals.per_class
    assert found(listing(("Musterstadt", HOSPITAL_TOWN)), "Klinik Musterstadt in Musterstadt") == [
        ("Klinik Musterstadt", LOCATION_HOSPITAL)]


# -- every class at a place ------------------------------------------------------------------------
PILOT = [entry("PILOT", "P7", PROFESSION), entry("PILOT", "S7", ID), entry("PILOT", "O7", OTHER)]


def test_a_place_has_every_class_whose_rule_of_context_holds_there() -> None:
    listed = recogniser_of(PILOT)
    text = "Er arbeitet als PILOT.\nTeilnahme an der Studie PILOT."
    assert found(listed, text) == [("PILOT", "OTHER+PROFESSION"), ("PILOT", "ID+OTHER")]
    first, second = listed.tag(text)
    assert [(a.code, a.cls, a.kind) for a in first.assignments] == [
        ("O7", OTHER, Kind.AS_WRITTEN), ("P7", PROFESSION, Kind.AS_WRITTEN)]
    assert [(a.code, a.cls, a.kind) for a in second.assignments] == [
        ("O7", OTHER, Kind.AS_WRITTEN), ("S7", ID, Kind.AS_WRITTEN)]
    assert listed.candidates(text)[0].classes == (OTHER, PROFESSION)


def test_three_classes_count_at_one_place() -> None:
    # in one line the word for study stands within forty characters of the first place too
    text = "Er arbeitet als PILOT in der Studie PILOT."
    first, second = recogniser_of(PILOT).tag(text)
    assert [(a.code, a.cls) for a in first.assignments] == [
        ("O7", OTHER), ("P7", PROFESSION), ("S7", ID)]
    assert [(a.code, a.cls) for a in second.assignments] == [("O7", OTHER), ("S7", ID)]


def test_a_class_whose_rule_refuses_the_place_is_absent_and_the_others_are_there() -> None:
    listed = recogniser_of(PILOT)
    assert found(listed, "Der PILOT hat angerufen.") == [("PILOT", OTHER)]
    assert found(listed, "Herr PILOT ist seit Jahren tätig.") == [("PILOT", OTHER)]
    assert found(listed, "Er ist PILOT von Beruf.") == [("PILOT", "OTHER+PROFESSION")]
    assert found(listed, "Die Studie PILOT läuft.") == [("PILOT", "ID+OTHER")]
    assert found(listed, "Der Pilot und der pilot.") == [("Pilot", OTHER)]  # a capital is kept
    assert found(recogniser_of(PILOT[:2]), "Der PILOT hat angerufen.") == []


def test_the_longest_span_is_the_place_and_a_shorter_entry_at_its_word_is_not_given() -> None:
    listed = recogniser_of([entry("Klinikum Nord", "H1", LOCATION_HOSPITAL),
                            entry("Klinikum", "O1", OTHER), entry("ZEBRA Nord", "S1", ID),
                            entry("ZEBRA", "O2", OTHER)])
    assert found(listed, "im Klinikum Nord und im Klinikum Süd") == [
        ("Klinikum Nord", LOCATION_HOSPITAL), ("Klinikum", OTHER)]
    # where the rule of the longer entry refuses the place, the shorter one has it
    text = ("ZEBRA Nord ist ein Verein in unserer schönen Stadt am großen Fluss. Die Studie ZEBRA"
            " Nord läuft.")
    assert found(listed, text) == [("ZEBRA", OTHER), ("ZEBRA Nord", ID)]


def test_the_first_profession_takes_the_cue_where_it_shares_its_place_too() -> None:
    text = "Sozialanamnese:\nTischler, verheiratet mit einer Arzthelferin."
    listed = recogniser_of([entry("Tischler", "P1", PROFESSION), entry("Tischler", "O1", OTHER),
                            entry("Arzthelferin", "P2", PROFESSION)])
    assert found(listed, text) == [("Tischler", "OTHER+PROFESSION")]
    # a place without a profession leaves the cue to the next one
    listed = recogniser_of([entry("Tischler", "O1", OTHER),
                            entry("Arzthelferin", "P2", PROFESSION)])
    assert found(listed, text) == [("Tischler", OTHER), ("Arzthelferin", PROFESSION)]


def test_two_packages_that_list_the_same_hospital_give_both_codes() -> None:
    listed = recogniser_of([
        entry("Musterklinik Nord GmbH", "H1", LOCATION_HOSPITAL, system="urn:x:directory"),
        entry("Musterklinik Nord", "K7", LOCATION_HOSPITAL, system="urn:x:own-list")])
    mention, = listed.tag("Verlegt aus der Musterklinik Nord.")
    assert [(a.system, a.code, a.cls, a.kind, a.term) for a in mention.assignments] == [
        ("urn:x:directory", "H1", LOCATION_HOSPITAL, Kind.AS_WRITTEN, "Musterklinik Nord GmbH"),
        ("urn:x:own-list", "K7", LOCATION_HOSPITAL, Kind.AS_WRITTEN, "Musterklinik Nord")]


def test_every_package_answers_for_itself_with_its_own_kind_of_match() -> None:
    one, other = "urn:x:one", "urn:x:other"
    listed = recogniser_of([
        entry("Muster", "M1", OTHER, system=one), entry("Musters", "M2", OTHER, system=one),
        entry("Muster", "E1", "employer", system=one), entry("Muster", "N1", OTHER, system=other)])
    mention, = listed.tag("des Musters")
    assert [(a.system, a.code, a.cls, a.kind) for a in mention.assignments] == [
        (one, "E1", "employer", Kind.INFLECTED),  # another class of the package: its own kind
        (one, "M2", OTHER, Kind.AS_WRITTEN),  # within package and class the better kind only
        (other, "N1", OTHER, Kind.INFLECTED)]  # another package: its own kind


def test_a_town_gives_a_hospital_beside_an_entry_of_another_class() -> None:
    entries = [entry("Musterstadt", "T1", HOSPITAL_TOWN),
               entry("Klinikum Musterstadt", "C1", "my own")]
    for order in (entries, entries[::-1]):
        mention, = recogniser_of(order).tag("im Klinikum Musterstadt")
        assert [(a.code, a.cls) for a in mention.assignments] == [
            ("C1", "my own"), ("T1", LOCATION_HOSPITAL)]


def test_neither_the_order_of_the_entries_nor_the_names_of_the_packages_change_anything() -> None:
    text = ("Dr. med. Erika Beispiel arbeitet als PILOT (Studie PILOT), früher bei den Piloten."
            " Verlegt aus der Musterklinik Nord ins Klinikum Musterstadt.")
    people = [at(text, "Erika Beispiel")]

    def result(names: tuple[str, ...], seed: int) -> list[tuple[int, str, list[Any]]]:
        a, b, c = names
        entries = [
            entry("PILOT", "P7", PROFESSION, system=a), entry("PILOT", "S7", ID, system=b),
            entry("PILOT", "O7", OTHER, system=c), entry("Piloten", "O8", OTHER, system=a),
            entry("Musterklinik Nord GmbH", "H1", LOCATION_HOSPITAL, system=a),
            entry("Musterklinik Nord", "K7", LOCATION_HOSPITAL, system=c),
            entry("Musterstadt", "T1", HOSPITAL_TOWN, system=b),
            entry("Klinikum Musterstadt", "C1", OTHER, system=c),
            entry("Musterklinik", "O9", OTHER, system=b), entry("Nord", "O10", OTHER, system=b),
            entry("Dr. med.", "A1", NAME_TITLE, system=a),
            entry("Dr. med.", "A9", NAME_TITLE, system=b)]
        random.Random(seed).shuffle(entries)
        return [(m.start, m.text, sorted((a.cls, a.code, a.kind, a.term) for a in m.assignments))
                for m in recogniser_of(entries).tag(text, people, nested=bool(seed % 2))]

    first = result(("urn:x:a", "urn:x:b", "urn:x:c"), 0)
    assert [(wording, [(cls, code) for cls, code, _kind, _term in concepts])
            for _start, wording, concepts in first] == [
        ("Dr. med.", [(NAME_TITLE, "A1"), (NAME_TITLE, "A9")]),
        ("PILOT", [(ID, "S7"), (OTHER, "O7"), (PROFESSION, "P7")]),
        ("PILOT", [(ID, "S7"), (OTHER, "O7")]),
        ("Piloten", [(OTHER, "O7"), (OTHER, "O8")]),
        ("Musterklinik", [(OTHER, "O9")]),
        ("Musterklinik Nord", [(LOCATION_HOSPITAL, "H1"), (LOCATION_HOSPITAL, "K7")]),
        ("Nord", [(OTHER, "O10")]),
        ("Klinikum Musterstadt", [(LOCATION_HOSPITAL, "T1"), (OTHER, "C1")])]
    for names in itertools.permutations(("urn:x:a", "urn:x:b", "urn:x:c", "https://z.example/q")):
        for seed in range(4):
            assert result(names[:3], seed) == result(("urn:x:a", "urn:x:b", "urn:x:c"), seed % 2), (
                names, seed)


def test_a_registry_number_at_a_listed_place_is_one_more_assignment_of_it() -> None:
    listed = recogniser_of([entry("NCT01234567", "O1", OTHER)])
    mention, = listed.tag("unter NCT01234567 geführt")
    assert [(a.system, a.code, a.cls) for a in mention.assignments] == [
        ("", "registry-number", ID), (URL, "O1", OTHER)]
    assert [m.text for m in listed.tag("NCT01234567, NCT76543210")] == [
        "NCT01234567", "NCT76543210"]


# -- every package and class answers for itself ----------------------------------------------------
def named(mentions: list[lexident.Mention]) -> list[tuple[str, list[tuple[str, str]]]]:
    """The mentions as their wording and the class and code of each assignment."""
    return [(m.text, [(a.cls, a.code) for a in m.assignments]) for m in mentions]


def test_entries_of_two_classes_overlap_each_where_its_own_rule_holds() -> None:
    listed = recogniser_of([entry("Zentrum ZEBRA", "H1", LOCATION_HOSPITAL),
                            entry("Zentrum", "O1", OTHER), entry("ZEBRA", "S1", ID)])
    # the hospital, the other entry inside it, and the study only beside a word for study
    assert named(listed.tag("Verlegt ins Zentrum ZEBRA.")) == [
        ("Zentrum", [(OTHER, "O1")]), ("Zentrum ZEBRA", [(LOCATION_HOSPITAL, "H1")])]
    text = "Die Studie am Zentrum ZEBRA läuft."
    mentions = listed.tag(text)
    assert named(mentions) == [
        ("Zentrum", [(OTHER, "O1")]), ("Zentrum ZEBRA", [(LOCATION_HOSPITAL, "H1")]),
        ("ZEBRA", [(ID, "S1")])]
    assert [(m.start, m.end) for m in mentions] == [(14, 21), (14, 27), (22, 27)]
    # without overlaps, for a program that replaces what it finds: the longest span only
    assert found(listed, text) == [("Zentrum ZEBRA", LOCATION_HOSPITAL)]


def test_entries_of_two_packages_overlap() -> None:
    one, other = "urn:x:directory", "urn:x:own-list"
    listed = recogniser_of([
        entry("Klinikum Nord", "H1", LOCATION_HOSPITAL, system=one),
        entry("Klinikum Nord Musterstadt", "K1", LOCATION_HOSPITAL, system=other),
        entry("Sportverein Musterdorf", "A1", OTHER, system=one),
        entry("Sportverein", "B1", OTHER, system=other),
        entry("Musterdorf", "B2", OTHER, system=other)])
    mentions = listed.tag("Vom Klinikum Nord Musterstadt in den Sportverein Musterdorf.")
    assert [(m.text, [(a.system, a.code) for a in m.assignments]) for m in mentions] == [
        ("Klinikum Nord", [(one, "H1")]), ("Klinikum Nord Musterstadt", [(other, "K1")]),
        ("Sportverein", [(other, "B1")]), ("Sportverein Musterdorf", [(one, "A1")]),
        ("Musterdorf", [(other, "B2")])]


def test_within_one_package_and_class_the_longest_wins_unless_nested_is_asked_for() -> None:
    listed = recogniser_of([
        entry("Sportverein Musterdorf", "C1", OTHER), entry("Sportverein", "C2", OTHER),
        entry("Musterdorf", "C3", OTHER), entry("Musterdorf Nord", "C4", OTHER)])
    text = "Im Sportverein Musterdorf Nord und im Sportverein."
    assert named(listed.tag(text)) == [
        ("Sportverein Musterdorf", [(OTHER, "C1")]), ("Sportverein", [(OTHER, "C2")])]
    # the shorter entries inside the longer one, not the one that reaches out of it
    assert named(listed.tag(text, nested=True)) == [
        ("Sportverein", [(OTHER, "C2")]), ("Sportverein Musterdorf", [(OTHER, "C1")]),
        ("Musterdorf", [(OTHER, "C3")]), ("Sportverein", [(OTHER, "C2")])]


def test_the_first_profession_after_a_cue_takes_it_within_its_package() -> None:
    text = "Sozialanamnese:\nTischler, verheiratet mit einer Arzthelferin."
    one = recogniser_of([entry("Tischler", "P1", PROFESSION),
                         entry("Arzthelferin", "P2", PROFESSION)])
    assert named(one.tag(text)) == [("Tischler", [(PROFESSION, "P1")])]
    # another package knows nothing of the first profession: its own first one takes the cue
    two = recogniser_of([entry("Tischler", "P1", PROFESSION, system="urn:x:one"),
                         entry("Arzthelferin", "P2", PROFESSION, system="urn:x:other")])
    assert named(two.tag(text)) == [
        ("Tischler", [(PROFESSION, "P1")]), ("Arzthelferin", [(PROFESSION, "P2")])]
    # a shorter profession inside a longer one is part of a place that counts: no cue of its own
    inside = recogniser_of([entry("Tischler und Zimmerer", "P3", PROFESSION),
                            entry("Zimmerer", "P4", PROFESSION), entry("Maurer", "P5", PROFESSION)])
    text = "Er arbeitet als Tischler und Zimmerer, der Maurer hat angerufen."
    assert named(inside.tag(text)) == [("Tischler und Zimmerer", [(PROFESSION, "P3")])]
    assert named(inside.tag(text, nested=True)) == [
        ("Tischler und Zimmerer", [(PROFESSION, "P3")]), ("Zimmerer", [(PROFESSION, "P4")])]


def test_a_registry_number_is_found_inside_a_listed_entry_too() -> None:
    listed = recogniser_of([entry("Studie NCT01234567", "O1", OTHER)])
    assert named(listed.tag("Die Studie NCT01234567 läuft.")) == [
        ("Studie NCT01234567", [(OTHER, "O1")]), ("NCT01234567", [(ID, "registry-number")])]
    assert found(listed, "Die Studie NCT01234567 läuft.") == [("Studie NCT01234567", OTHER)]


def test_the_titles_of_every_package_stand_in_one_chain() -> None:
    one, other = "urn:x:one", "urn:x:other"
    listed = recogniser_of([entry("Dr. med.", "A1", NAME_TITLE, system=one),
                            entry("Prof.", "A2", NAME_TITLE, system=one),
                            entry("Dr.", "B1", NAME_TITLE, system=other),
                            entry("Prof.", "B2", NAME_TITLE, system=other)])
    text = "Prof. Dr. med. Erika Beispiel und Prof. Dr. Hans Meier"
    people = [at(text, "Erika Beispiel"), at(text, "Hans Meier")]
    assert [(m.text, [(a.system, a.code) for a in m.assignments])
            for m in listed.tag(text, people)] == [
        # "Dr." of the other package stands at no person and at no title here
        ("Prof. Dr. med.", [(one, "A1"), (one, "A2"), (other, "B2")]),
        ("Prof. Dr.", [(one, "A2"), (other, "B1"), (other, "B2")])]
    # a title of one package reaches the person through a title only another package lists
    own = recogniser_of([entry("Dr. med.", "A1", NAME_TITLE, system=one),
                         entry("PD", "B3", NAME_TITLE, system=other)])
    text = "PD Dr. med. Erika Beispiel"
    assert [(m.text, [a.code for a in m.assignments])
            for m in own.tag(text, [at(text, "Erika Beispiel")])] == [
        ("PD Dr. med.", ["A1", "B3"])]


def test_a_registry_number_is_assigned_no_concept() -> None:
    mention, = Recogniser().tag("Studie NCT01234567")
    assert (mention.start, mention.end, mention.text) == (7, 18, "NCT01234567")
    assert mention.assignments == (lexident.Assignment(
        system="", version="", code="registry-number", display="", cls=ID,
        kind=Kind.AS_WRITTEN, term=""),)


def test_an_entry_without_a_concept_says_its_class_and_its_term() -> None:
    mention, = listing(("Sportverein Musterdorf", OTHER)).tag("im Sportverein Musterdorfs")
    assert mention.assignments == (lexident.Assignment(
        "", "", "", "", OTHER, Kind.INFLECTED, "Sportverein Musterdorf"),)


def test_places_are_code_points() -> None:
    text = "😀 Äußerst müde, arbeitet als Tischler 🙂."
    mention, = listing(("Tischler", PROFESSION)).tag(text)
    assert (mention.start, mention.end) == (29, 37)  # not UTF-16 units, not bytes
    assert text[mention.start:mention.end] == mention.text == "Tischler"


# -- titles ----------------------------------------------------------------------------------------
def test_a_chain_of_titles_is_one_mention_and_may_cross_one_line_break() -> None:
    listed = listing(("Prof.", NAME_TITLE), ("Dr.", NAME_TITLE), ("M. Sc.", NAME_TITLE))
    text = "Prof. Dr. Dr.\nHans Meier, M. Sc.\n\nDr. Erika Beispiel\n\nM. Sc."
    people = [at(text, "Hans Meier"), at(text, "Erika Beispiel")]
    mentions = listed.tag(text, people)
    assert [m.text for m in mentions] == ["Prof. Dr. Dr.", "M. Sc.", "Dr."]
    assert [a.term for a in mentions[0].assignments] == ["Prof.", "Dr."]  # each title once


def test_a_title_between_two_persons_is_given_once() -> None:
    listed = listing(("Dr. med.", NAME_TITLE))
    text = "Hans Meier, Dr. med. Erika Beispiel"
    people = [at(text, "Hans Meier"), at(text, "Erika Beispiel")]
    assert [(m.start, m.text) for m in listed.tag(text, people)] == [(12, "Dr. med.")]


def test_a_title_that_overlaps_what_is_taken_is_left_out() -> None:
    listed = listing(("Dr.", NAME_TITLE), ("Prof.", NAME_TITLE))
    text = "Prof. Dr. Hans Meier"
    candidates = listed.candidates(text, title=True)
    person = at(text, "Hans Meier")
    assert [m.text for m in titles(text, candidates, [person])] == ["Prof. Dr."]
    assert titles(text, candidates, [person], taken=[(6, 9)]) == []
    assert titles(text, candidates, [at(text, "Dr. Hans Meier")]) == [
        lexident.Mention(0, 5, "Prof.", candidates[0].assignments)]
    assert titles(text, candidates, []) == [] and titles(text, candidates, [(4, 4)]) == []


# -- from packages ---------------------------------------------------------------------------------
def test_tag_reads_the_store_and_types_what_it_finds(tmp_path: Path) -> None:
    with lexident.open_store(tmp_path / "identifiers.sqlite") as store:
        store.add_package(invented())
        mentions = tag(LETTER, store, persons=[at(LETTER, "Erika Beispiel")])
        assert [(m.text, [(a.code, a.cls, a.kind) for a in m.assignments]) for m in mentions] == [
            ("Dr. med.", [("A1", NAME_TITLE, Kind.AS_WRITTEN)]),
            ("Tischlerin", [("P1", PROFESSION, Kind.AS_WRITTEN)]),
            ("Sportverein Musterdorf", [("C1", "club", Kind.AS_WRITTEN)]),
            ("Musterklinik Nord", [("H1", LOCATION_HOSPITAL, Kind.AS_WRITTEN)]),
            ("Krankenhaus Musterstadt", [("T1", LOCATION_HOSPITAL, Kind.AS_WRITTEN)]),
            ("ZEBRA", [("S1", ID, Kind.AS_WRITTEN)]),
            ("NCT01234567", [("registry-number", ID, Kind.AS_WRITTEN)]),
            ("Hb", [("L1", "laboratory", Kind.AS_WRITTEN)])]
        hospital = mentions[3].assignments[0]
        assert (hospital.system, hospital.version, hospital.display, hospital.term) == (
            URL, "3", "Musterklinik Nord GmbH", "Musterklinik Nord GmbH")
        assert all(LETTER[m.start:m.end] == m.text for m in mentions)
        assert [m.text for m in tag(LETTER, store)] == [m.text for m in mentions[1:]]


def test_classes_and_packages_narrow_what_is_looked_for(tmp_path: Path) -> None:
    def texts(**choice: object) -> list[str]:
        return [m.text for m in tag(LETTER, store, **choice)]  # type: ignore[arg-type]

    with lexident.open_store(tmp_path / "identifiers.sqlite") as store:
        store.add_package(invented())
        person = at(LETTER, "Erika Beispiel")
        assert texts(classes=[PROFESSION]) == ["Tischlerin"]
        assert texts(classes=[LOCATION_HOSPITAL]) == ["Musterklinik Nord",
                                                      "Krankenhaus Musterstadt"]
        assert texts(classes=[HOSPITAL_TOWN]) == []  # no type: a town is never tagged
        assert texts(classes=[ID]) == ["ZEBRA", "NCT01234567"]
        assert texts(classes=["club", "laboratory"]) == ["Sportverein Musterdorf", "Hb"]
        assert texts(classes=[NAME_TITLE], persons=[person]) == ["Dr. med."]
        assert texts(classes=[PROFESSION], persons=[person]) == ["Tischlerin"]
        assert texts(packages=["urn:x:another"]) == ["NCT01234567"]
        assert texts(packages=[URL], classes=["club"]) == ["Sportverein Musterdorf"]


def test_the_recogniser_is_built_once_and_again_when_the_store_changes(tmp_path: Path) -> None:
    with lexident.open_store(tmp_path / "identifiers.sqlite") as store:
        store.add_package(invented())
        first = recogniser(store)
        assert recogniser(store) is first and recogniser(store, classes=[ID]) is not first
        assert first.per_class == {LOCATION_HOSPITAL: 1, PROFESSION: 2, ID: 1, NAME_TITLE: 1,
                                   "club": 1, "laboratory": 2}
        store.hide(URL, "P1")
        store.add_term(URL, "C1", Term("Turnverein Musterdorf"))
        assert recogniser(store) is not first
        text = "Er arbeitet als Tischler im Turnverein Musterdorf."
        assert [m.text for m in tag(text, store)] == ["Turnverein Musterdorf"]


def test_a_store_opened_for_reading_is_tagged_from_and_nothing_is_written(tmp_path: Path) -> None:
    file = tmp_path / "inside a program" / "identifiers.sqlite"
    with lexident.open_store(file) as written:
        written.add_package(invented())
    before = sorted(p.name for p in file.parent.iterdir())
    with lexident.open_store(file, readonly=True) as store:
        assert store.readonly and len(tag(LETTER, store)) == 7
    assert sorted(p.name for p in file.parent.iterdir()) == before


def test_stores_in_memory_are_kept_apart() -> None:
    with Store(":memory:") as one, Store(":memory:") as two:
        one.add_package(invented())
        two.add_package(Package(url=URL, concepts=[Concept("C2", "Musterwerk AG", "employer")]))
        assert [m.text for m in tag("Tischler von Beruf im Musterwerk AG", one)] == ["Tischler"]
        assert [m.text for m in tag("Tischler von Beruf im Musterwerk AG", two)] == [
            "Musterwerk AG"]


def test_packages_are_recognised_without_any_store() -> None:
    listed = recogniser_of(lexcor.entries_of([invented()]))
    assert [m.text for m in listed.tag(LETTER)] == [
        "Tischlerin", "Sportverein Musterdorf", "Musterklinik Nord", "Krankenhaus Musterstadt",
        "ZEBRA", "NCT01234567", "Hb"]
    only = recogniser_of(lexcor.entries_of([invented()], classes=[PROFESSION]),
                         registry_numbers=False)
    assert [m.text for m in only.tag(LETTER)] == ["Tischlerin"]


def test_the_library_says_its_version_and_its_types() -> None:
    from importlib.metadata import version

    assert lexident.__version__ == version("lexident")  # the code and the package agree
    assert len(lexident.TYPES) == len(set(lexident.TYPES)) == 25
    assert {LOCATION_HOSPITAL, PROFESSION, ID, NAME_TITLE, OTHER} <= set(lexident.TYPES)
    assert lexident.HOSPITAL_TOWN not in lexident.TYPES


def test_the_annotation_document_keeps_a_persons_decisions(tmp_path: Path) -> None:
    text = "Herr Tischler, gelernter Tischler, kam aus der Musterklinik Nord; Studie NCT01234567."
    invented = Package(url="https://example.org/CodeSystem/invented", version="1", concepts=[
        Concept("H1", "Musterklinik Nord GmbH", LOCATION_HOSPITAL),
        Concept("P1", "Tischler", PROFESSION)])
    with lexident.open_store(tmp_path / "lexident.sqlite") as store:
        store.add_package(invented)
        document = lexident.annotate(text, store)
        assert document.made_with == f"lexident {lexident.__version__}"
        assert document.settings == {"packages": [], "classes": [], "nested": False}
        assert lexident.annotate(text, store, classes=[ID, PROFESSION], nested=True).settings == {
            "packages": [], "classes": [ID, PROFESSION], "nested": True}
        assert [p["url"] for p in document.packages] == ["https://example.org/CodeSystem/invented"]
        assert [(n.exact, a.cls) for n, a in document.assignments(None)] == [
            ("Tischler", PROFESSION), ("Musterklinik Nord", LOCATION_HOSPITAL),
            ("NCT01234567", ID)]
        document.reject(document.mentions[0].id)
        again = lexident.annotate(text, store, annotation=document)
        assert [a.status for _n, a in again.assignments(None)] == [
            "rejected", "proposed", "proposed"]
        assert "Tischler" not in str(again.positions()) and PROFESSION in str(again.positions())
