# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""Rules of context: where a word of a list identifies someone.  The rules are PseudonyMed's."""

from __future__ import annotations

from lexident import registry_numbers
from lexident.context import beside, in_context, profession_in_context, study_in_context
from lexident.types import ID, LOCATION_HOSPITAL, PROFESSION


def at(text: str, word: str) -> tuple[int, int]:
    start = text.index(word)
    return start, start + len(word)


def test_a_profession_counts_with_a_cue_directly_before_it() -> None:
    for sentence in ("Er arbeitet seit 2010 als Tischler.", "Er ist gelernter Tischler.",
                     "Er ist Tischler.", "Beruf: Tischler", "Ausbildung zum Tischler begonnen.",
                     "Sie war früher Tischler.", "Der ehemalige Tischler lebt allein."):
        assert profession_in_context(sentence, *at(sentence, "Tischler")), sentence
    for sentence in ("Der Tischler hat angerufen.", "Tischler und Nachbarn halfen.",
                     "Er arbeitet gern. Tischler kamen."):
        assert not profession_in_context(sentence, *at(sentence, "Tischler")), sentence


def test_a_profession_counts_with_a_cue_directly_after_it() -> None:
    for sentence in ("Tischler von Beruf.", "Als Tischler tätig gewesen.", "Tischler im Ruhestand",
                     "Tischler, seit 2019 in Rente", "Tischler a.D."):
        assert profession_in_context(sentence, *at(sentence, "Tischler")), sentence
    sentence = "Tischler kamen. Sie waren lange dort tätig."
    assert not profession_in_context(sentence, *at(sentence, "Tischler"))  # another sentence


def test_a_profession_counts_in_the_paragraph_of_the_social_history() -> None:
    text = "Sozialanamnese:\nverheiratet, zwei Kinder, Tischler, Nichtraucher."
    assert profession_in_context(text, *at(text, "Tischler"))
    text = "Sozialanamnese:\nverheiratet.\nBefund:\nDer Tischler war da."
    assert not profession_in_context(text, *at(text, "Tischler"))  # the next heading ends it


def test_after_a_form_of_address_a_profession_is_a_name() -> None:
    for sentence in ("Herr Bauer ist seit Jahren tätig.", "Frau Koch ist Köchin von Beruf.",
                     "Fam. Bauer ist verzogen.", "Dr. Koch war tätig."):
        word = "Bauer" if "Bauer" in sentence else "Koch"
        assert not profession_in_context(sentence, *at(sentence, word)), sentence


def test_the_first_profession_after_a_cue_takes_the_cue() -> None:
    text = "Sozialanamnese:\nTischler, verheiratet mit einer Arzthelferin."
    first, second = at(text, "Tischler"), at(text, "Arzthelferin")
    assert profession_in_context(text, *first)
    assert profession_in_context(text, *second)  # asked on its own, it has the cue
    assert not profession_in_context(text, *second, boundary=first[1])


def test_a_study_needs_a_word_for_study_in_the_same_line() -> None:
    for sentence in ("Teilnahme an der ZEBRA-Studie.", "Die Studie ZEBRA läuft.",
                     "ZEBRA (randomisiert, doppelblind)", "Einschluss in ZEBRA am Prüfzentrum"):
        assert study_in_context(sentence, *at(sentence, "ZEBRA")), sentence
    for sentence in ("Sie braucht ZEBRA.", "Studie\nZEBRA", "ZEBRA\nwar eine Studie",
                     "Die Studie, über die wir lange und ausführlich sprachen, hieß ZEBRA."):
        assert not study_in_context(sentence, *at(sentence, "ZEBRA")), sentence


def test_every_other_class_counts_wherever_it_stands() -> None:
    text = "Der Tischler hat angerufen."
    span = at(text, "Tischler")
    assert not in_context(PROFESSION, text, *span) and not in_context(ID, text, *span)
    assert in_context(LOCATION_HOSPITAL, text, *span) and in_context("my own", text, *span)


def test_registry_numbers_are_found_wherever_they_stand() -> None:
    text = ("Registriert unter DRKS00012345 und NCT01234567, ISRCTN12345678, EudraCT-Nr. "
            "2019-001234-56 und EU CT 2023-501234-12-00.")
    assert [text[a:b] for a, b in registry_numbers(text)] == [
        "DRKS00012345", "NCT01234567", "ISRCTN12345678", "2019-001234-56", "2023-501234-12-00"]
    assert registry_numbers("Laborwert 2019-001234-56 ohne Bezeichnung, NCT0123456") == []
    assert [text[a:b] for text in ("Eudra CT: 2004-123456-78",) for a, b in
            registry_numbers(text)] == ["2004-123456-78"]


def test_a_registry_number_two_patterns_find_is_given_once() -> None:
    text = "EudraCT 2023-501234-12-00"  # the label of the old register, a number of the new
    assert [text[a:b] for a, b in registry_numbers(text)] == ["2023-501234-12-00"]


def test_beside_means_blanks_one_comma_and_one_line_break_at_most() -> None:
    for between in ("", " ", ", ", " ,\n ", "\n", "\t"):
        assert beside(between), repr(between)
    for between in (" und ", ",,", "\n\n", ". ", " - "):
        assert not beside(between), repr(between)
