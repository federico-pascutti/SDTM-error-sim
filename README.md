# SDTM-error-sim

A small, simulated clinical study built to answer one question: **when an error enters clinical trial data, which validation layer
catches it?** The project creates a clean study, seeds it with known errors, runs it through edit checks and CDISC CORE, and measures
which layer detects each one.

This is the everyday question of a clinical data manager: which checks can be trusted, and where human review is still needed.

Next step: [SDTM-to-ADaM](https://github.com/federico-pascutti/SDTM-to-ADaM) takes the clean SDTM of this study and builds the ADaM datasets and report tables in R.

Standards and tools: CDISC CDASH, SDTM v2.0 / SDTMIG v3.4, CDISC CORE 1.0.0, XPT v5, Dataset-JSON 1.1, edit checks following SCDM
principles, Python 3.12.

Everything is fictional: the sponsor, the drug, the sites and the subjects. There are no real patient data.

## Main result

- **Layer 1:** an edit check on the raw data opens a query to the site.
- **Layer 2:** CDISC CORE reports a new finding on the SDTM datasets.
- **Layer 3:** neither, so the error is left for a person to find. Only some of these records appear in a review listing.

<!-- begin:summary -->

| Seeded defects | Strict | Inclusive |
| --- | --- | --- |
| layer 1 (edit check query) | 9 | 9 |
| layer 2 (CORE finding) | 7 | 8 |
| reached layer 3 | 13 | 12 |
| total | 29 | 29 |
| expected layer was right | 23 | 24 |

<!-- end:summary -->

<!-- begin:false-positive-totals -->

| False positives | Findings |
| --- | --- |
| query: total | 0 |
| CORE: total | 23 |

<!-- end:false-positive-totals -->

Each layer sees a different kind of error. Edit checks catch values that break a rule of the protocol or the CRF. CORE catches broken
structure and inconsistency between records. Most of what reaches layer 3 is plausible: a valid value that is simply wrong. There are
exceptions. Some invalid values also reached layer 3: no CORE rule that ran checks the terms in D09 and D13, and the rule that D15
triggered reported another record.

"Strict" and "inclusive" are two ways to credit CORE, explained with every defect and three worked cases in
[docs/results.md](docs/results.md).

The experiment was also repeated with other seeds. Almost every defect gets the same result whenever it can be injected, and
[docs/robustness.md](docs/robustness.md) shows the counts and explains the exceptions.

### Errors that no layer shows

These errors reach the final datasets and appear in no review listing.

<!-- begin:not-in-any-listing -->

| Defect | Error | Domain | Layer |
| --- | --- | --- | --- |
| D06 | Adult weight of about 7 kg. | VS | 3 |
| D13 | Sex not mapped to controlled terminology. | DM | 3 |
| D15 | Numeric result without a unit. | VS | 3 |
| D18 | Subject assigned to the wrong arm compared with the randomization list. | DM | 3 |
| D20 | Diastolic pressure transcribed with swapped digits, still plausible. | VS | 3 |
| D22 | The same person apparently enrolled twice under two subject numbers. | DM | 3 |
| D24 | Derived TNSS total that does not equal the sum of its four items. | QS | 3 |
| D25 | Wrong bottle dispensed, from the other treatment arm (a real dosing and unblinding risk). | DA | 3 |

<!-- end:not-in-any-listing -->

## How it works

1. Generate a clean raw study (one CSV per CRF form). This is the truth.
2. Seed the site errors listed in [defects/catalog.yaml](defects/catalog.yaml).
3. Run the edit checks of [study/dvp.yaml](study/dvp.yaml) and open queries.
4. The simulated site answers each query and corrects the queried data.
5. Map the clean data and the corrected data to SDTM (XPT and Dataset-JSON).
6. Seed the programming errors in the SDTM datasets.
7. Run CORE on both studies.
8. Write the listings for human review.
9. Match every seeded error to the queries and to the CORE findings that the clean study does not have.

The expected layer of each error was written before any detection code ran, and it was never changed to match the results. The edit checks
were programmed without looking at the catalog. How ambiguous cases are read is recorded in
[docs/scoring_readings.md](docs/scoring_readings.md) and [study/amendments.md](study/amendments.md).

## How to run

You need Linux, `make`, [uv](https://docs.astral.sh/uv/) and Python 3.12.

```
uv sync
make test
```

On WSL 1, `uv sync` can fail with 'Cannot allocate memory'. Run it again. If a package is then missing (for example
'No module named yaml'), run `uv sync --reinstall`; this fixed it in a fresh clone.

The full experiment also needs CDISC CORE 1.0.0: download `core-ubuntu-latest.zip` from release v1.0.0 of the
[CDISC rules engine](https://github.com/cdisc-org/cdisc-rules-engine/releases), and unzip it so that the executable is
`tools/core/core/core`. Then:

```
make all
```

| Command | What it does |
|---|---|
| `make all` | The whole experiment and the tables of this page and `docs/results.md`; about 10 minutes, almost all of it CORE |
| `make test` | The tests; CORE is not needed |
| `make reference` | Downloads the CDISC controlled terminology file from NCI EVS; only the terminology tests need it, and they are skipped without it |
| `make sweep` | Repeats the experiment with 20 other seeds; more than 3 hours. If it stops, run it again and it continues |

The same seed always gives the same data. To try another seed, run for example `make SEED=2 all`. It writes everything to
`output/seed-2/`, with the result tables in `output/seed-2/results/`, and does not change `output/results/` or these pages. With some
seeds a defect cannot be injected, and the run stops with a message that names it (seed 5, for example, has no subject for D17).
`make sweep` records those cases and continues.

## Repository map

| Path | Content |
|---|---|
| `study/` | Protocol summary, CRF specification, data validation plan, amendments |
| `defects/` | Catalog of the seeded errors |
| `spec/` | Raw-to-SDTM mapping specification |
| `reference/` | Source of each numeric threshold; version of the controlled terminology |
| `src/`, `tests/` | The Python package and its tests |
| `docs/` | Results, scoring readings, and the CORE and edit check findings on the clean study |
| `output/results/` | Result tables as CSV; all other outputs are rebuilt with `make` |

### Build phases

Some files mention the phase in which something was done:

1. Study design: protocol, CRF, thresholds, validation plan, defect catalog
2. Clean raw study
3. Clean SDTM mapping
4. CORE on the clean study
5. Edit checks, queries and review listings
6. Defect injection and scoring
7. Results, README and seed sweep

## Simplifications and limits

**Experiment**
- The errors were chosen by the author, and each one is seeded once. The counts are not detection rates for real studies.
- The validation plan was amended after a draft of the catalog existed. The changes and reasons are in `study/amendments.md`.
- The injection and scoring readings were set before the first run on seeded data, but after reading the CORE rule definitions and the CORE
  report on the clean study.
- Nobody reviewed the listings, so layer 3 means "not detected".
- The site always corrects a queried error to the true value. Real sites sometimes do not.

**Scoring**
- CORE findings are matched by record. A rule that reports another record of the same group gives no credit, as happened with D15.
- A finding that the clean study already has on the same record gives no credit.
- CORE rules that fire on the clean study whatever the values are ignored (`docs/core_findings.md`).
- For inserted or deleted records (D05, D07, D19, D26) the injection log lists only the variables named in the catalog.

**Edit checks**
- Height and weight have no range check, because no citable limit was found.
- The EDC data are not reconciled with the randomization list.
- A few fields are not covered by any rule (`docs/query_findings.md`, "Known limits").

**CORE and SDTM**
- One CORE version was used. Rules that were skipped or ended in an execution error are not passes (`docs/core_findings.md`).
- There is no Define-XML and there are no SUPP-- datasets. Of the trial design domains, only TS exists.
- Adverse events are coded with a fake dictionary. Concomitant medications and medical history are not coded.
- Site text is in Spanish; accents are removed in SDTM, which is ASCII only.

**Study design**
- The nasal symptom score is recorded at visits, not in a daily diary, and there are no instantaneous scores or pollen counts.
- Adults only. Pregnancy is an exclusion criterion, but no test is collected.
- There is no efficacy analysis: the project studies the data, not the drug.
- Frequencies and ranges in the simulated data are assumptions chosen to look plausible (`src/sdtm_error_sim/assumptions.py`).

## Sources

- FDA. *Allergic Rhinitis: Developing Drug Products for Treatment. Guidance for Industry.* September 2018.
- FDA. *Standard Safety Tables and Figures: Integrated Guide.* Version 2.0, April 2025.
- SCDM. *Edit Check Design Principles.* J Soc Clin Data Manag. 2023;1(1):18. doi:10.47912/jscdm.338
- Kahn MG et al. *A harmonized data quality assessment terminology and framework.* eGEMs. 2016;4(1):1244. doi:10.13063/2327-9214.1244
- ICH E6 (Good Clinical Practice) and ICH E2A (definition of a serious adverse event).
- CDISC SDTM v2.0, SDTMIG v3.4 and the CDISC Rules Engine (CORE) 1.0.0.
- SDTM Controlled Terminology 2026-09-25, NCI Enterprise Vocabulary Services.

## MedDRA

MedDRA® is a registered trademark of the International Council for Harmonisation (ICH). This repository contains no MedDRA terms, codes or
files. The dictionary in `tests/fixtures/` is invented: every term starts with "FAKE" and every code starts with 9.

## License

[MIT](LICENSE)

## Author

Federico Pascutti

Bachelor's degree in Biotechnology and PhD candidate in molecular biology, moving into clinical data management.

https://www.linkedin.com/in/federico-pascutti
