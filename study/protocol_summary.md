# Protocol summary: FICT-RHI-201

> Everything in this study is fictional: the sponsor, the drug, the sites and the subjects.
> The design follows the FDA guidance *Allergic Rhinitis: Developing Drug Products for Treatment* (September 2018),
> cited below as "FDA AR guidance", with the simplifications listed at the end.

## 1. Design

| Item | Value |
|---|---|
| Study | FICT-RHI-201 |
| Title | A Phase II, Randomized, Double-Blind, Placebo-Controlled Study of FICT-001 10 mg in Seasonal Allergic Rhinitis (fictional study) |
| Trial type | Efficacy and safety |
| Add-on to existing treatment | No |
| Registry identifier | None (fictional study, not registered) |
| Data cutoff | 31-DEC-2025 |
| Sponsor | Fictional Sponsor |
| Phase | II |
| Indication | Seasonal allergic rhinitis (SAR) |
| Investigational product | FICT-001 10 mg, oral H1 antihistamine, one tablet once daily |
| Comparator | Matching placebo tablet |
| Design | Randomized, double-blind, placebo-controlled, parallel group, with a single-blind placebo run-in (FDA AR guidance V.A) |
| Randomization | 1:1, blocks of 4 within each site |
| Sites | 101 Argentina, 102 Chile, 103 Mexico (identified only by number and country) |
| Sample | 64 screened, 4 screen failures, 60 randomized (30 per arm, 20 per site) |
| Study period | March to December 2025. Each site runs in its local pollen season: site 103 (Mexico) March to May 2025; sites 101 (Argentina) and 102 (Chile) September to December 2025 (FDA AR guidance V.A: randomize within each center over a short period) |
| Double-blind treatment | 4 weeks (FDA AR guidance V.A asks for at least 2 weeks in SAR) |

## 2. Periods and visits

| Visit | Name | Study day | Window | Epoch |
|---|---|---|---|---|
| V1 | Screening | Day -7 | Day -9 to -5 | SCREENING, then RUN-IN |
| V2 | Baseline and randomization | Day 1 | Day 1 (first double-blind dose) | TREATMENT |
| V3 | Week 2 | Day 15 | Day 12 to 18 | TREATMENT |
| V4 | Week 4 / end of treatment | Day 29 | Day 26 to 32 | TREATMENT |
| ET | Early termination | Any day after V2 | - | TREATMENT |

- Day 1 is the day of the first double-blind dose. There is no Day 0.
- Single-blind placebo run-in: from V1 to the day before V2 (5 to 9 days). Subjects take placebo tablets without knowing it.
- A subject who stops early has an ET visit with the V4 assessments.

## 3. Schedule of assessments

| Assessment | V1 | V2 | V3 | V4 / ET |
|---|---|---|---|---|
| Informed consent | X | | | |
| Demographics (incl. race and ethnicity) | X | | | |
| Medical history | X | | | |
| Inclusion / exclusion criteria | X | X | | |
| Vital signs, sitting | X | X | X | X |
| Height and weight | X | | | |
| TNSS (see section 5) | X | X | X | X |
| Tablet count (compliance) | | X | X | X |
| Dispense study drug | X (placebo run-in) | X | X | |
| Randomization | | X | | |
| Adverse events | X | X | X | X |
| Concomitant medications | X | X | X | X |
| Disposition (DS) | X (consent; screen failures at V1) | X (randomization; screen failures at V2) | | X |

Vital signs: systolic and diastolic blood pressure and pulse (sitting), temperature. Height and weight (standing) at V1 only.

Bottles: the run-in placebo bottle holds 14 tablets; each double-blind bottle (dispensed at V2 and V3) holds 28 tablets.
Both cover the longest possible interval between visits with spare tablets, and every bottle is returned at the next visit.

Randomization list: produced by the sponsor's interactive response system (IxRS), outside the EDC. It holds each
randomized subject's arm and the bottle numbers assigned to that subject. It is the only source of the treatment
arm, because the study is blinded and the CRF does not record the treatment.

## 4. Eligibility

### Inclusion criteria
| ID | Criterion | Source |
|---|---|---|
| I1 | Signed informed consent before any study procedure | ICH E6 |
| I2 | Age 18 to 65 years at informed consent | Protocol |
| I3 | History of SAR to a seasonal pollen for at least 2 years | FDA AR guidance V.B |
| I4 | Positive skin prick test to a relevant seasonal pollen within 12 months before V1: wheal at least 3 mm larger than the diluent control, with erythema | FDA AR guidance V.B |
| I5 | At V1 and at V2: at least 3 of the 4 TNSS symptoms rated 2 (moderate) or 3 (severe) | FDA AR guidance V.B ("at least moderate" for all or most symptoms) |
| I6 | Run-in compliance of at least 80 % by tablet count at V2 | Protocol |

### Exclusion criteria
| ID | Criterion | Source |
|---|---|---|
| E1 | Asthma other than mild intermittent asthma | FDA AR guidance V.C |
| E2 | Use of a prohibited medication within its washout period before V1 (section 6) | FDA AR guidance V.C |
| E3 | Start of allergen immunotherapy, or a change in its dose, within 1 month before V1 | FDA AR guidance V.B |
| E4 | Pregnant or breastfeeding | Protocol |

Screen failures (4): two fail I5, one fails I4, one fails E2.

## 5. Efficacy: Total Nasal Symptom Score (TNSS)

- Four symptoms: rhinorrhea, nasal congestion, nasal itching, sneezing (FDA AR guidance V.F.3 and VI.A).
- Each rated by the subject: 0 = absent, 1 = mild, 2 = moderate, 3 = severe.
- TNSS = sum of the four scores, 0 to 12.
- Reflective score: the subject rates the previous 12 hours.
- Recorded at each visit (simplification: the FDA AR guidance asks for daily diary scores).
- Endpoint for this simulation: change from baseline (V2) in TNSS at V4. No efficacy analysis is part of the project.

## 6. Prohibited medications

Washout before V1, and prohibited from V1 until V4 / ET (FDA AR guidance V.C):

| Medication | Washout before V1 |
|---|---|
| Intranasal or systemic corticosteroids | 1 month |
| Leukotriene modifiers | 1 month |
| Intranasal cromolyn | 2 weeks |
| Cetirizine, fexofenadine, loratadine, desloratadine, hydroxyzine | 10 days |
| Other intranasal or systemic antihistamines | 3 days |
| Intranasal or systemic decongestants | 3 days |

The guidance gives 5 to 10 days for the second-generation antihistamines; the protocol uses the upper limit, 10 days.

## 7. Safety

- Adverse events are collected from informed consent until V4 / ET.
- Conditions that started before informed consent are medical history, not adverse events.
- Treatment-emergent: an adverse event that starts on or after Day 1.
- Seriousness criteria are recorded for every adverse event (death, life-threatening, hospitalization,
  disability, congenital anomaly, other medically important event).
- Expected profile: 1 to 2 adverse events per subject on average, slightly more on FICT-001,
  mainly somnolence and headache.

## 8. Disposition

- 58 subjects complete V4.
- 2 randomized subjects stop early: one because of an adverse event (study drug withdrawn, recorded consistently
  in AE and DS) and one by subject decision (withdrawal by subject). Both have an ET visit.
- 4 screen failures (section 4).

## 9. SDTM domains in scope

Standards: SDTM v2.0 and SDTMIG v3.4, with SDTM Controlled Terminology 2026-09-25.

DM, IE, MH, AE, CM, EX, DA, VS, QS, DS, TS. DA holds the tablet counts. EX has one run-in record (placebo) and one record
per double-blind interval between visits. AE terms are coded with a fake dictionary in everything that is published
(MedDRA cannot be redistributed); MH and CM are not coded. Other trial design domains (TA, TE, TV, TI, SE, SV) are out of scope.

## 10. Simplifications compared with the FDA AR guidance

- TNSS recorded at visits, not in a daily diary; no instantaneous score.
- No pollen counts per site (the guidance recommends them for SAR).
- Adults only (the guidance asks for pediatric data across a full development program, not in each trial).
- No efficacy analysis: the project studies data cleaning and validation, not the drug effect.
- E4 (pregnancy) is an eligibility criterion only; no pregnancy test is collected.
- No reconciliation between the EDC and the randomization list: in a real study the IxRS controls which bottles each
  subject receives.

## 11. Subject numbers and roles (for the simulation)

- SUBJID is the screening number within each site, starting at 001: site 101 screens 001-022, site 102 screens
  001-021, site 103 screens 001-021 (64 in total).
- Screen failures: 101-004 (I5, at V1), 101-015 (I5, at V2 after the run-in), 102-009 (I4, at V1), 103-012 (E2, at V1).
- Early discontinuations: 102-006 (adverse event, study drug withdrawn) and 103-017 (withdrawal by subject).
- Every other screened subject is randomized and completes V4 (20 randomized per site).
- Partial dates, as sites record them when the exact day is unknown: at least 3 medical history start dates and at
  least 2 adverse event start dates are partial (month and year known).

## Sources

- FDA. *Allergic Rhinitis: Developing Drug Products for Treatment. Guidance for Industry.* September 2018.
  https://www.fda.gov/media/71158/download
- ICH E6 Good Clinical Practice.
