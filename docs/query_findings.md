# Edit check queries on the clean study

The edit checks of `study/dvp.yaml` run on the clean raw data with `make queries`. The full logs stay in `output/queries/`
and are not committed.

## DVP readings, decided by Federico Pascutti, 2026-12-25

The conditions in `study/dvp.yaml` are written in words. Where the words leave room, the checks use the readings below.
They were written here before the checks ran for the first time and before any seeded data existed, except the rows marked
"recorded after the clean run".

| Rule | Reading |
|---|---|
| All rules | Randomized = the subject has a DS RANDOMIZED record |
| All rules that use Day 1 | Day 1 = the V2 date (protocol section 2) = the date of the DS RANDOMIZED record. It is never derived from EX dates. Without that record, window rules do not run for the subject, and `rule_summary.csv` shows it |
| EC036, EC044 | A double-blind EX record has EX.VISIT V3, V4 or ET; the V2 record is the run-in |
| EC005 | An early termination on the last day of the window counts as before the window ends |
| EC006 | The export is final (data cutoff 31-DEC-2025), so every V4 window has ended. For a missing end-of-study record, the text lists all three options: COMPLETED, ADVERSE EVENT or WITHDRAWAL BY SUBJECT |
| EC036 | V2 date = Day 1 as defined above. Two intervals that share a day overlap |
| EC040 | A birth date after consent also fires; the age is shown as "no calculable" / "not calculable" |
| EC042 | Days = V2 date minus V1 date, both from DADAT |
| RL002 | "One month before V1" = the same day one calendar month earlier, clamped to the last day of that month (31-MAR-2025 gives 28-FEB-2025) |
| EC005 | Checks only V2, V3 and V4, and only the forms VS, QS and DA. DVP wording: "A randomized subject has no VS, QS or DA record for a scheduled visit (V2, V3, V4)". Recorded after the clean run, before any seeded data existed; code unchanged |
| EC010, EC013 | A unit outside the allowed list opens a query from each rule. DVP wording: EC010: "A field of type choice in study/crf_spec.csv holds a value that is not in its allowed_values." EC013: "The unit does not match the test". Recorded after the clean run, before any seeded data existed; code unchanged |
| EC036 | The overlap part also runs for a subject without Day 1, because it does not use the V2 date. DVP wording: "or two EX intervals of the same subject overlap". Recorded after the clean run, before any seeded data existed; code unchanged |
| EC040 | Runs only for randomized subjects. DVP wording: "and the subject was randomized". Recorded after the clean run, before any seeded data existed; code unchanged |
| EC041 | Runs only for randomized subjects. DVP wording: "The subject was randomized and, at V1 or at V2". Recorded after the clean run, before any seeded data existed; code unchanged |
| EC042 | Runs only for randomized subjects. DVP wording: "The subject was randomized and run-in compliance is below 80 %". Recorded after the clean run, before any seeded data existed; code unchanged |
| EC044 | Checks EX at V3, V4 and ET (the double-blind records), and DS, VS, QS and DA at V3 and V4. DVP wording: "A subject with a SCREEN FAILURE record has double-blind EX records or data at V3 or V4."; form: "DS, EX, VS, QS, DA". Recorded after the clean run, before any seeded data existed; code unchanged |
| EC005 | A subject whose early-termination date is blank or invalid is skipped. Not stated in dvp.yaml. Decided by Federico Pascutti, 2026-12-25: the blank or invalid value already gets its own query (EC001, EC010 or EC011), so this rule does not query the same error again. Recorded after the clean run, before any seeded data existed; code unchanged. |
| EC041 | A blank or invalid score counts as possibly high, so it does not fire the rule by itself. Not stated in dvp.yaml. Decided by Federico Pascutti, 2026-12-25: the blank or invalid value already gets its own query (EC001, EC010 or EC011), so this rule does not query the same error again. Recorded after the clean run, before any seeded data existed; code unchanged. |

## Result

- Random seed 20261218. Round 0: first run, no fixes. It opened **0 queries**, so no fix round was needed.
- With seeds 1 to 12 the checks also opened 0 queries.
- With no queries, the audit trail is empty and the raw data after the queries are byte-identical to the clean raw data.

A query on clean data would be classified here with the classes of `docs/core_findings.md`:

- **fixed**: an error in the checks, the generator or the mapping; present in one round and absent from the next.
- **expected**: the data are correct and the rule fires as written; the reason names the recorded decision.
- **open**: anything else. No query is open.

**Can credit a defect in Phase 6** is "yes" when the rule opens no query on clean data, so any query it opens on seeded data
comes from a change in the data.

| Rule | Records checked | Queries, round 0 | Class | Can credit a defect in Phase 6 | Note |
|---|---|---|---|---|---|
| EC001 | 23997 | 0 | - | yes |  |
| EC002 | 0 | 0 | - | yes | No clean adverse event is serious, so the rule had nothing to check. Its tests cover it. |
| EC003 | 107 | 0 | - | yes |  |
| EC004 | 4 | 0 | - | yes |  |
| EC005 | 531 | 0 | - | yes | 4 subjects without Day 1 not evaluated |
| EC006 | 124 | 0 | - | yes |  |
| EC010 | 10574 | 0 | - | yes |  |
| EC011 | 1814 | 0 | - | yes |  |
| EC012 | 1644 | 0 | - | yes |  |
| EC013 | 1104 | 0 | - | yes |  |
| EC020 | 976 | 0 | - | yes |  |
| EC021 | 244 | 0 | - | yes |  |
| EC022 | 180 | 0 | - | yes |  |
| EC030 | 1402 | 0 | - | yes |  |
| EC031 | 285 | 0 | - | yes |  |
| EC032 | 87 | 0 | - | yes |  |
| EC033 | 115 | 0 | - | yes |  |
| EC034 | 591 | 0 | - | yes | 4 subjects without Day 1 not evaluated |
| EC035 | 253 | 0 | - | yes |  |
| EC036 | 180 | 0 | - | yes | 4 subjects without Day 1: only the overlap part runs |
| EC040 | 60 | 0 | - | yes |  |
| EC041 | 120 | 0 | - | yes |  |
| EC042 | 60 | 0 | - | yes |  |
| EC043 | 64 | 0 | - | yes |  |
| EC044 | 4 | 0 | - | yes |  |
| EC050 | 89 | 0 | - | yes |  |
| EC051 | 89 | 0 | - | yes |  |
| EC052 | 21 | 0 | - | yes |  |
| EC053 | 64 | 0 | - | yes |  |
| EC060 | 128 | 0 | - | yes |  |
| EC061 | 64 | 0 | - | yes |  |
| EC062 | 2440 | 0 | - | yes |  |
| EC063 | 89 | 0 | - | yes |  |

"Records checked" counts what each rule looks at: records, pages, visits or subjects, and for EC001, EC010, EC011 and EC012 one
per field. The 4 subjects without Day 1 are the screen failures (101-004, 101-015, 102-009 and 103-012), who are not randomized.

## Known limits

### Day 1

A wrong DS RANDOMIZED date shifts every visit window of that subject, so EC034 can query correct visit dates. Phase 6 reports these as false positives.

### Fields that no rule checks

Found on 2026-12-25 by comparing `study/dvp.yaml` with `study/crf_spec.csv`. The DVP stays as it is (decision by Federico
Pascutti, 2026-12-25), so the edit checks cannot detect these errors:

- VSPOS blank for SYSBP, DIABP or PULSE (EC001 covers only fields with required = Y).
- IECAT blank when IEYN = N (EC004 covers only IETESTCD).
- EXDOSE other than 1 (EC010 covers only choice fields, and EC012 only checks that it is a number).
- STUDYID, SITEID and SUBJID outside their allowed values or format (they are text fields).
