<!-- SPDX-FileCopyrightText: 2026 fre.ms -->
<!-- SPDX-License-Identifier: MIT -->

# lexident: design

Draft 0.1, 26 November 2026. Stage 0.1 is begun (section 9). Everything else of what it describes exists
today inside PseudonyMed and is to move here in stages.

## 1 Purpose

lexident finds identifying information in German clinical text: names, dates, places, hospitals, occupations,
numbers, contact details. It says where each stands and of which type it is, for a person to check. It does not
replace anything: what becomes a pseudonym, what is blacked out and what may stay is for the program that calls
it.

It stands on **lexcor**, the core it shares with lexterm: packages and their store, recognition in four stages
with kinds of match, the annotation document with origin and status, the windows, the bench. lexident adds what
is about identifying information: its packages, its rules of context, its patterns, its types and its output.

The conditions of the core hold here too: no special hardware, packaging, the same result for the same input.

## 2 Where it stands

| Part | What it does |
|---|---|
| optdoc | cleans up scans and photos and reads their text |
| lexterm | finds medical terms; tells which words must not be taken for a name |
| **lexident** | finds identifying information and types it |
| PseudonyMed | joins the three and keeps what is its own: pseudonyms and their store, redaction in text and PDF, the re-check, the estimate of residual risk, re-identification, the steps of its window |

PseudonyMed decides what happens to a mention. An example of why this must stay apart: the annotation guideline
lexident follows marks every date, PseudonyMed replaces only the date of birth. lexident finds and types;
the caller chooses.

## 3 Types

The types are those of the GeMTeX annotation guideline for de-identification (2nd version, September 2025), so
that results can be compared with corpora annotated by it and read by tools that know it.

| Type | Examples | Found by |
|---|---|---|
| `NAME_PATIENT`, `NAME_RELATIVE` | the patient, a wife, a guardian | the patient's package (stage 3); names of people nobody listed by a recogniser that is switched on (stage 4) |
| `NAME_DOCTOR`, `NAME_EXT` | referrers, authors, other persons | the patient's package where the caller knows them; stage 4 |
| `NAME_TITLE` | "Dr. med.", "Prof." | a list, only directly beside a name (stage 4) |
| `NAME_USERNAME` | a signature code | pattern |
| `DATE_BIRTH`, `DATE_DEATH`, `DATE` | | patterns for dates in every form German letters use, also written out; birth and death by the label before them or the patient's package |
| `AGE` | "66-jährig", "im Alter von 66 Jahren" | pattern |
| `LOCATION_STREET`, `LOCATION_CITY`, `LOCATION_ZIP`, `LOCATION_COUNTRY`, `LOCATION_STATE` | | the patient's package; lists of municipalities and postcodes with rules of context |
| `LOCATION_HOSPITAL`, `LOCATION_ORGANIZATION` | | lists (hospitals of Germany and Switzerland; Austria fetched on request), a user's own entries |
| `ID` | insurance number, case number, study acronym, registry number | patterns, also behind a label ("Fall-Nr."); a list of studies |
| `CONTACT_PHONE`, `CONTACT_FAX`, `CONTACT_EMAIL`, `CONTACT_URL` | | patterns |
| `PROFESSION` | "gelernter Tischler" | a list of occupations, only next to a cue |
| `LOCATION_OTHER`, `OTHER` | | a user's own entries |

Not marked, following the guideline: eponyms ("Morbus Parkinson"), names of scales and protocols, marital
status, religion, codes of classifications. Eponyms are the reason lexident asks lexterm which words are
medical.

## 4 Packages

Packages are lexcor's: FHIR CodeSystems with a licence, an overlay for a user's changes, a store. The class of
a concept is its type from section 3. A class that is none of these types is a user's own and is matched
wherever it stands.

One class is a helper and no type: a concept of the class `hospital-town` is a town that has a hospital. It is
never tagged itself; it forms the short names hospitals go by ("Klinikum", "Krankenhaus" and the like with the
town), and a hit through such a name is a `LOCATION_HOSPITAL` assigned to the town's concept. Where a listed
hospital has that very name, the hit is assigned to the hospital. A term a package calls an abbreviation is
matched in nothing but its own spelling, as titles and the acronyms of studies always are.

| Package | Source and licence | How it gets to the user |
|---|---|---|
| hospitals of Germany | Destatis, directory of hospitals | bundled |
| hospitals of Switzerland | Federal Office of Public Health | bundled |
| hospitals of Austria | ministry of health; reprint only for non-commercial purposes | fetched from the ministry on the user's request |
| occupations | classification of occupations (KldB 2010) | bundled |
| academic titles | own list | bundled |
| clinical studies | ClinicalTrials.gov and the German register DRKS | bundled |
| municipalities, postcodes | Destatis; OpenStreetMap (ODbL) | bundled |
| a user's own entries | | the user's |

These are the lists PseudonyMed carries today, with the licences its README names; each is checked again when
it moves.

**The patient is a package too, handed over by the caller for one call** (stage 3): name, birth name, date of
birth, address, telephone, e-mail, insurance number, relatives, referrers, case numbers. lexident never keeps
it: it is not written to the store, and nothing of it goes into a log.

## 5 What lexident adds to recognition

### 5.1 Rules of context

A word of a list identifies someone only in some surroundings. The rules are those PseudonyMed has tried on
some 730,000 characters of German prose:

- **Hospital**: anywhere, by its official name and its main part; a name of one word only beside a word for
  hospital; "Klinikum", "Krankenhaus" and the like with a town that has a hospital.
- **Occupation**: only with a cue directly before ("gelernter", "arbeitet als", "Beruf:") or after ("von
  Beruf", "im Ruhestand"), or in the paragraph of the social history; never after a form of address. "Bauer"
  after "Herr" is a name.
- **Study**: an acronym only in its registered spelling and with a word for study in the same line; registry
  numbers always.
- **Title**: only directly beside a name that was found.

Every listed spelling of an entry is looked for. Where two entries of a class have the same words, they are
one form only when they match the very same texts; otherwise each is a form of its own: "Dipl.-Med." beside
"Dipl.-med.", an acronym in other capitals, a word with and without a capital at its start, a name with and
without its closing full stop. What is found therefore does not depend on the order in which a store hands out
its entries. PseudonyMed looks for the first of two spellings only; here lexident finds more than PseudonyMed,
on purpose (since 0.2.0).

Nothing chooses between classes or between packages; that is for a person who checks the result (since 0.2.1):

- **A place has every class that counts there.** Where entries of several classes list the same words
  ("PILOT" as a profession, as the acronym of a study and as an entry of the user's own), every class whose
  rule of context holds at the place is given, in one mention. A class whose rule refuses the place is absent
  there and the others are not.
- **Every package and class answers for itself.** The entries of one class in one package are read on their
  own: from a word on the longest of them whose rule holds is a mention, and the next begins after it. What
  another class or another package finds has no say in it, so mentions may overlap: "Klinikum Nord" as a
  hospital, and "Klinikum" or "Nord" as an entry of another class or of another package inside it, each where
  its own rule holds. Within one package and class a shorter entry inside a longer one is given only when it
  is asked for (`nested`), then as a part of the mention around it. The first profession after a cue takes
  the cue; this is counted within one package, so that two packages each give their first.
- **A better kind of match shuts out a worse one within one package and class** (lexcor does so within one
  package): where a term is listed as written, no other term of that package and class is assigned to the
  same words by its stem; another package or class that matches them by a worse kind is assigned too, with
  its own kind.
- **Titles** of all packages stand in one chain beside a person: a title counts directly at the person or
  directly at a title that counts, whichever package lists it, and the chain is one mention.
- **Without overlaps**, for a program that replaces what it finds: `candidates` reads all packages and classes
  as one, the longest span from a word on is the place, with every class that counts there, and the next place
  begins after it. This is the form PseudonyMed's step has.

They enter at the place lexcor gives a library's rules (its design, section 4.5).

### 5.2 Patterns

What has a form and no list: dates, ages, telephone and fax numbers, e-mail and web addresses, insurance
numbers, bank numbers, registry numbers, and values behind a label. Each pattern is a small recogniser of its
own with its type. Patterns tolerate what text recognition does to digits and letters (0 and O, 1 and l),
because scans are where they are needed most.

### 5.3 Variants of a known person

From the patient's package lexident forms what a text may spell: the name in every case and order, with and
without title and form of address, the date of birth in every form, the street with and without number, and,
for text from text recognition, forms that are a few letters off. This is PseudonyMed's present recognition of
the patient; here a spelling a little off is wanted, because the truth is known: the patient's name is in the
text, the question is only where.

### 5.4 Names nobody listed

Relatives, colleagues and places that no package holds are found today by a language model (spaCy's German
model) inside PseudonyMed, with rules that keep medical words and ordinary nouns from being taken for names.
In lexident this is a **recogniser that is switched on** (lexcor's design, section 4.7): the first learning
module, and the place where a better one can be tried against the bench.

## 6 Output

- **Mentions and assignments** of lexcor, for a program that calls the library (0.1): a mention is a place in
  the text in code points, each of its assignments says the type (as its class), the concept of the package
  that matched (system, version, code, name, term) and how the text spells it (as written, spelling variant,
  inflected). A mention names every concept that lists its words, as five studies may share an acronym, in
  every class that counts there and from every package, by package, code and class: it maps to one FHIR
  CodeableConcept with a coding for each. Mentions come by their start, then their end, and those of different
  packages or classes may overlap. A registry number found by its form is assigned no concept: the code is
  `registry-number`, the system empty; where it stands at a listed place it is one more assignment of it. A
  chain of titles beside a person is one mention with the concepts of its titles.
- **The annotation document** of lexcor, with the type as the class of each assignment.
- **UIMA CAS** with the layer and the types of the guideline, the form of the annotated corpus named below, so
  that a result opens in INCEpTION and a corpus annotated there can be read.
- **Without the wording.** An annotation document holds the words it found, and those words are the patient's
  data. For reports and logs lexident writes a form with positions and types only.

There is no output for FHIR: an identifier in a text is not a concept.

## 7 Bench

A corpus annotated by people with exactly these types is freely available: **GraSCCo_PII_V2** (Zenodo
15747389, CC BY 4.0), 63 invented German discharge letters, 248,686 characters, 1,436 annotations:

| Type | Annotations | | Type | Annotations |
|---|---:|---|---|---:|
| `DATE` | 632 | | `LOCATION_STREET` | 36 |
| `NAME_PATIENT` | 166 | | `LOCATION_HOSPITAL` | 35 |
| `NAME_DOCTOR` | 154 | | `CONTACT_PHONE` | 19 |
| `NAME_TITLE` | 139 | | `AGE` | 19 |
| `DATE_BIRTH` | 61 | | `CONTACT_FAX` | 8 |
| `LOCATION_CITY` | 59 | | `PROFESSION` | 2 |
| `ID` | 59 | | seven further types | 10 |
| `LOCATION_ZIP` | 38 | | | |

What it shows before anything is measured: the lists of today's identifier step (hospitals, occupations,
studies) answer for well under a tenth of what a letter holds; dates and names are most of it. The worth of
lexident is in stages 2 to 4.

The bench measures, per type, what is found and what is tagged wrongly, for each stage and for PseudonyMed as
it is today. **PseudonyMed today is the line no stage may fall below.** That line is measured
([report](../reports/Vergleichslinie%20PseudonyMed.md), in German): with the patient's name and date of birth
known, PseudonyMed covers 34 % of all annotations and 60 % of those that are not plain dates; the patient's
name in 99 % of its places (since the first measurement showed that it missed the surname shortened to its
initial, "Herr K.", and a rule for that was added), the date of birth in all. Telephone and fax
numbers and ages it does not look for at all, and of its hits one in three stands at no annotated place.

## 8 Moving out of PseudonyMed

PseudonyMed's promise is that nothing identifying leaves the computer unnoticed, and its recognition is what
keeps it. So:

- a stage moves only when lexident's result on the bench is at least PseudonyMed's;
- before and after every stage PseudonyMed's outputs on its synthetic documents are compared byte for byte, as
  was done when its identifiers were renamed;
- PseudonyMed's re-check, which searches the finished document once more, uses lexident as well and stays
  PseudonyMed's.

## 9 Stages

1. **0.1** The lists with their rules of context and the registry numbers: what PseudonyMed's step
   "Identifikatoren" does today. The bench with GraSCCo_PII_V2 and PseudonyMed's present result as the line.

   *Begun, lexident 0.1.0; every listed spelling and the core's annotation document since 0.2.0; every class
   and every package for itself since 0.2.1.* The recogniser of that step is here as a library with a command
   line. It finds what PseudonyMed finds and, by rules of its own, more (section 5.1): every listed spelling
   of an entry is looked for, where PseudonyMed looks for the first of two (218 acronyms and titles of its
   lists were never found, and the result hung on the order of the entries); a place has every class that
   counts there, where PseudonyMed gives it one; every package and class answers for itself, where PseudonyMed
   reads all its lists as one. Built from the same 49,343 rows, lexident indexes 83,487 forms, 205 more than
   PseudonyMed. What that comes to:

   - on the 375 texts of GraSCCo, GraSCCo_PII_V2 and Mantra (531,452 characters) both give the same 23 hits
     and 563 titles: no letter there uses one of the other spellings, and no place there has two classes or
     lies inside another;
   - on texts made of every entry in the spellings a letter may use (36.7 million characters) PseudonyMed
     gives 310,626 hits and 19,355 titles; lexident gives 1,808 mentions and 47 titles beyond them (1,581
     acronyms of studies, 190 professions, 37 hospitals), 123 mentions with two classes (a profession that is
     the acronym of a study as well), 2,262 mentions that overlap another, and 27 of PseudonyMed's hits make
     way for a mention with another span;
   - on 50,000 invented texts over invented lists in three packages lexident gives 39,422 mentions beyond
     PseudonyMed's 489,095 hits and chains of titles, 3,179 with more than one class and 60,938 that overlap
     another, and 616 of PseudonyMed's make way.

   On every one of these texts lexident gives exactly what PseudonyMed gives once these rules are in it in
   place of its own (and a registry number that two patterns find is given once), and the same whichever way
   round its entries and its packages come. The scripts are in `bench/`. Still to come in this stage: the
   lists as packages (none is bundled yet; the licence of each is checked when it moves), PseudonyMed's change
   to an adapter, and the bench by types.
2. **0.2** Patterns: contact details, numbers, dates and ages.
3. **0.3** The patient as a package: variants, text from text recognition.
4. **0.4** Names nobody listed, as a recogniser that is switched on; titles beside names.

After 0.4 PseudonyMed holds no recognition of its own.

## 10 Open questions

1. **Dates**: the guideline marks all of them, and they are 44 % of the corpus. Whether a caller wants them
   depends on its purpose; lexident marks them and lets a caller choose types.
2. **The estimate of residual risk** is PseudonyMed's. It could become a library of its own later; it reads
   lexident's result but is not part of it.
3. **The first learning module** for names (section 5.4): keep spaCy's model, or measure others first.
4. **Lists of other countries.**
