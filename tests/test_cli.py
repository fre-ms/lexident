# SPDX-FileCopyrightText: 2026 fre.ms
# SPDX-License-Identifier: MIT
"""The command line: the core's, under lexident's name, with its store and its rules."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from lexcor import set_language

from lexident.cli import main


@pytest.fixture(autouse=True)
def default_language() -> Iterator[None]:
    yield
    set_language(None)


@pytest.fixture
def files(tmp_path: Path) -> Path:
    (tmp_path / "list.csv").write_text(
        "term,code,display,class\nTischler,P1,,PROFESSION\n"
        "Musterklinik Nord GmbH,H1,,LOCATION_HOSPITAL\nMusterstadt,T1,,hospital-town\n",
        encoding="utf-8")
    (tmp_path / "letter.txt").write_text(
        "Herr Tischler arbeitet als Tischler. Zuvor Musterklinik Nord, dann Klinikum Musterstadt"
        " (NCT01234567).", encoding="utf-8")
    return tmp_path


def run(folder: Path, *arguments: str) -> int:
    return main(["--store", str(folder / "store.sqlite"), *arguments])


def test_a_list_goes_in_and_a_text_is_tagged_by_the_rules_of_context(
        files: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(files, "--json", "packages", "import", str(files / "list.csv"), "--url",
               "urn:x:invented") == 0
    taken = json.loads(capsys.readouterr().out)["package"]
    assert (taken["url"], taken["concepts"], taken["terms"]) == ("urn:x:invented", 3, 3)

    assert run(files, "--json", "tag", str(files / "letter.txt")) == 0
    mentions = json.loads(capsys.readouterr().out)["mentions"]
    assert [(m["start"], m["exact"], [(a["code"], a["class"]) for a in m["assignments"]])
            for m in mentions] == [
        (27, "Tischler", [("P1", "PROFESSION")]),  # not the name after "Herr"
        (43, "Musterklinik Nord", [("H1", "LOCATION_HOSPITAL")]),
        (67, "Klinikum Musterstadt", [("T1", "LOCATION_HOSPITAL")]),
        (89, "NCT01234567", [("registry-number", "ID")])]
    assert mentions[1]["assignments"][0] == {
        "system": "urn:x:invented", "version": "", "code": "H1",
        "display": "Musterklinik Nord GmbH", "class": "LOCATION_HOSPITAL",
        "term": "Musterklinik Nord GmbH", "match": {"kind": "as written"}}

    assert run(files, "--json", "tag", str(files / "letter.txt"), "--class", "PROFESSION") == 0
    assert [m["exact"] for m in json.loads(capsys.readouterr().out)["mentions"]] == ["Tischler"]
    assert run(files, "tag", str(files / "letter.txt"), "--class", "ID") == 0
    line = capsys.readouterr().out.strip()  # the wording of the line is the core's
    assert line.startswith("89-100\tNCT01234567\t") and "registry-number" in line


def test_the_store_is_lexident_s_own_and_so_is_the_name(
        files: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEXCOR_DATA", str(files / "data"))
    assert main(["--language", "en", "packages", "list"]) == 0
    english = capsys.readouterr().out.strip()
    assert [p.name for p in (files / "data").iterdir()] == ["lexident.sqlite"]
    assert main(["--language", "de", "packages", "list"]) == 0
    assert english and capsys.readouterr().out.strip() not in ("", english)
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "usage: lexident" in capsys.readouterr().out


def test_an_error_has_a_kind_and_both_wordings(files: Path,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    assert run(files, "--json", "tag", str(files / "letter.txt"), "--package", "missing") == 1
    error = json.loads(capsys.readouterr().out)
    assert error["error"] == "no-package" and set(error["message"]) == {"de", "en"}
    assert "missing" in error["message"]["de"] and "missing" in error["message"]["en"]


def test_nested_gives_the_shorter_entries_inside_a_longer_one(
        files: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (files / "own.csv").write_text(
        "term,code,class\nSportverein Musterdorf,C1,club\nSportverein,C2,club\n", encoding="utf-8")
    (files / "note.txt").write_text("Im Sportverein Musterdorf aktiv.", encoding="utf-8")
    assert run(files, "packages", "import", str(files / "own.csv"), "--url", "urn:x:own") == 0
    capsys.readouterr()
    assert run(files, "--json", "tag", str(files / "note.txt")) == 0
    assert [m["exact"] for m in json.loads(capsys.readouterr().out)["mentions"]] == [
        "Sportverein Musterdorf"]
    assert run(files, "--json", "tag", str(files / "note.txt"), "--nested") == 0
    assert [m["exact"] for m in json.loads(capsys.readouterr().out)["mentions"]] == [
        "Sportverein", "Sportverein Musterdorf"]


def test_every_run_chooses_its_lists_and_can_be_repeated_as_recorded(
        files: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lexcor import load_annotation, open_store

    (files / "own.csv").write_text("term,code,class\nSchreiner,P2,PROFESSION\n", encoding="utf-8")
    (files / "letter.txt").write_text("Er arbeitet als Tischler, früher als Schreiner.",
                                      encoding="utf-8")
    assert run(files, "packages", "import", str(files / "list.csv"), "--url", "urn:x:list") == 0
    assert run(files, "packages", "import", str(files / "own.csv"), "--url", "urn:x:own") == 0
    capsys.readouterr()
    assert run(files, "--json", "tag", str(files / "letter.txt"), "--without", "urn:x:own") == 0
    assert [m["exact"] for m in json.loads(capsys.readouterr().out)["mentions"]] == ["Tischler"]
    document = files / "letter.json"
    assert run(files, "tag", str(files / "letter.txt"), "--without", "urn:x:own",
               "--annotation", str(document)) == 0
    recorded = load_annotation(document)
    assert [p["url"] for p in recorded.packages] == ["urn:x:list"]
    assert recorded.settings["packages"] == ["urn:x:list"]
    assert run(files, "tag", str(files / "letter.txt"), "--annotation", str(document),
               "--repeat") == 0
    with open_store(files / "store.sqlite") as store:
        store.hide("urn:x:list", "P1", "Tischler")
    capsys.readouterr()
    assert run(files, "--json", "tag", str(files / "letter.txt"), "--annotation", str(document),
               "--repeat") == 1
    refused = json.loads(capsys.readouterr().out)
    assert refused["error"] == "not-repeatable"
    assert "urn:x:list hat andere eigene Änderungen" in refused["message"]["de"]
