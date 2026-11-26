<!-- SPDX-FileCopyrightText: 2026 fre.ms -->
<!-- SPDX-License-Identifier: MIT -->

# Vergleichslinie: PseudonyMeds heutige Erkennung

Stand 26. November 2026. Bevor etwas aus PseudonyMed nach lexident zieht, ist hier gemessen, was PseudonyMed
heute findet. Unter diese Linie darf keine Stufe von lexident fallen.

## Aufbau

- **Korpus:** GraSCCo_PII_V2 (Zenodo 15747389, CC BY 4.0): 63 erfundene deutsche Arztbriefe, 248.686 Zeichen,
  1.436 von Menschen gesetzte Annotationen in den Typen der GeMTeX-Leitlinie.
- **PseudonyMed** im Stand e26e125, mit Fachvokabular, Identifikatoren und Namenserkennung (spaCy), jeder Brief
  als Textdatei, einmal ohne jedes Wissen über den Patienten, einmal mit Namen und Geburtsdatum, wie es sie aus
  dem Adressbuch bekommt. Anschrift, Telefon, Angehörige und Zuweiser waren nicht mitgegeben.
- **Gezählt:** Eine annotierte Stelle gilt als gefunden, wenn Treffer mindestens ihre Hälfte decken. Der Typ
  wird nicht verglichen.
- Skript: [`bench/pseudonymed_line.py`](../bench/pseudonymed_line.py). Das Korpus liegt nicht im Repo.

## Ergebnis

| Typ | Annotationen | ohne Patientendaten | Name und Geburtsdatum bekannt |
|---|---:|---:|---:|
| `DATE` | 632 | 0 % | 1 % |
| `NAME_PATIENT` | 166 | 73 % | 99 % |
| `NAME_DOCTOR` | 154 | 63 % | 63 % |
| `NAME_TITLE` | 139 | 59 % | 60 % |
| `DATE_BIRTH` | 61 | 2 % | 100 % |
| `ID` | 59 | 14 % | 14 % |
| `LOCATION_CITY` | 59 | 68 % | 68 % |
| `LOCATION_ZIP` | 38 | 13 % | 13 % |
| `LOCATION_STREET` | 36 | 14 % | 14 % |
| `LOCATION_HOSPITAL` | 35 | 37 % | 37 % |
| `CONTACT_PHONE` | 19 | 0 % | 0 % |
| `AGE` | 19 | 0 % | 0 % |
| `CONTACT_FAX` | 8 | 0 % | 0 % |
| `PROFESSION` | 2 | 100 % | 100 % |
| sieben weitere Typen | 10 | | |
| **alle** | **1.436** | **26 %** | **34 %** |
| **alle ohne `DATE`** | **804** | **47 %** | **60 %** |

Treffer insgesamt 578 bzw. 684; davon liegen 191 bzw. 194 an keiner annotierten Stelle, fast alle aus der
Namenserkennung (109 vermeintliche Orte, 79 vermeintliche Personen).

## Was das zeigt

- **Was PseudonyMed kennt, findet es.** Das Geburtsdatum in allen 61 Fällen und in jeder Schreibweise
  („21/06/1967“, „5.7.54“, „2023-04-26“), den Namen des Patienten in 165 von 166.
- **Die erste Messung (Stand 5ce972d) fand den Namen nur in 160 von 166 Fällen.** Alle sechs verpassten waren
  Initialen des Nachnamens („Herr K.“, „Frau I.“, „M.“ allein). PseudonyMed hat daraufhin eine Regel bekommen
  (e26e125): der Anfangsbuchstabe eines bekannten Nachnamens nach einer Anrede, nicht aber vor einem weiteren
  Namen („Herr M. Schmidt“). Sie schließt fünf der sechs Fälle und bringt keinen Treffer außerhalb annotierter
  Stellen. Offen bleibt „M.“ ohne Anrede: Ein einzelner Buchstabe mit Punkt ist zu oft etwas anderes.
- **Datumsangaben** sind 44 % des Korpus. PseudonyMed lässt sie mit Absicht stehen (nur das Geburtsdatum wird
  ersetzt); die Leitlinie markiert alle. Das ist eine Frage des Zwecks, keine Schwäche.
- **Was nur die Namenserkennung finden kann, findet sie zu rund zwei Dritteln:** Ärzte 63 %, Orte 68 %,
  Patientennamen ohne Vorwissen 73 %. Dafür ist jeder dritte ihrer Treffer keine annotierte Angabe.
- **Was ein Muster bräuchte, fehlt:** Telefon und Fax 0 %, Altersangaben 0 %, Postleitzahlen und Straßen 13 bis
  14 %, Kennnummern 14 %. PseudonyMed sucht diese Angaben nur, wenn sie zum Patienten gehören und mitgegeben
  sind; die Briefköpfe der Kliniken bleiben stehen.
- **Kliniken** aus der Liste: 37 %.

## Folgerung für lexident

Der größte Zugewinn liegt in Stufe 0.2 (Muster für Datum, Alter, Telefon, Fax, Postleitzahl, Kennnummern): Sie
allein betrifft mehr als die Hälfte aller Annotationen. Stufe 0.1 (Listen) betrifft unter ein Zehntel. Die
Namenserkennung ist der Teil, an dem ein besseres zuschaltbares Verfahren am meisten zu gewinnen und, bei jedem
dritten Treffer daneben, am meisten zu verbessern hat.

## Grenzen der Messung

- Die Briefe sind erfunden und wenige; die Namen folgen keiner echten Verteilung.
- Der Patient wurde aus den Annotationen selbst gewonnen (längste Namensnennung, annotiertes Geburtsdatum). In
  der Wirklichkeit kennt PseudonyMed auch Anschrift, Telefon, Angehörige und Zuweiser, was hier fehlt und die
  Quote der zweiten Spalte heben würde.
- Gewertet ist, ob eine Stelle gedeckt ist, nicht, ob der Typ stimmt.
