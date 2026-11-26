# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Recognition: each class by its rule of context, the kinds of match, and what a mention
says.  The cases of the rules are those of PseudonyMed's tests, with invented entries."""

from __future__ import annotations

from pathlib import Path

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
    return [(text[c.start:c.end], c.cls) for c in recogniser.candidates(text)]


def entry(term: str, code: str, cls: str, kind: str = "synonym") -> Entry:
    return Entry(term, URL, "3", code, term, cls, "de", kind)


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
    assert chosen["TISCHLER", text.index("TISCHLER")] == ["P1"]  # two classes: package and code
    assert chosen["Musterwerks", text.index("Musterwerks")] == ["W3"]  # the word as it stands
    assert chosen["Krankenhaus Musterstadt", text.index("Krankenhaus")] == ["C1"]  # not the town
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


def test_of_two_classes_the_one_that_lists_the_word_as_it_stands_comes_first() -> None:
    for first, second in (("Musters", "Muster"), ("Muster", "Musters")):
        listed = listing((first, "one class"), (second, "another"))
        assert found(listed, "Musters") == [("Musters", "one class" if first == "Musters"
                                             else "another")]


def test_between_two_classes_the_entry_that_comes_first_by_package_and_code_decides() -> None:
    for codes in (("A1", "A2"), ("A2", "A1")):
        entries = [entry("Muster", codes[0], "one class"), entry("MUSTER", codes[1], "another")]
        wins = "one class" if codes[0] == "A1" else "another"
        for order in (entries, entries[::-1]):
            assert found(recogniser_of(order), "Muster MUSTER") == [("Muster", wins),
                                                                    ("MUSTER", wins)]
    # a town that has a hospital comes after every listed entry
    entries = [entry("Musterstadt", "A1", HOSPITAL_TOWN),
               entry("Klinikum Musterstadt", "Z9", "my own")]
    for order in (entries, entries[::-1]):
        assert found(recogniser_of(order), "Klinikum Musterstadt") == [
            ("Klinikum Musterstadt", "my own")]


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
    assert lexident.__version__ == "0.2.0"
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
        assert [p["url"] for p in document.packages] == ["https://example.org/CodeSystem/invented"]
        assert [(n.exact, a.cls) for n, a in document.assignments(None)] == [
            ("Tischler", PROFESSION), ("Musterklinik Nord", LOCATION_HOSPITAL),
            ("NCT01234567", ID)]
        document.reject(document.mentions[0].id)
        again = lexident.annotate(text, store, annotation=document)
        assert [a.status for _n, a in again.assignments(None)] == [
            "rejected", "proposed", "proposed"]
        assert "Tischler" not in str(again.positions()) and PROFESSION in str(again.positions())
