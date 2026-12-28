# Injection and scoring readings

Decided by Federico Pascutti, 2026-12-28, before the first run on seeded data. They are not changed to fit results.
They were set after reading `defects/catalog.yaml`, the CORE report on the clean study and the CORE rule definitions.
Changes to the catalog targets are in `study/amendments.md`, section "Defect injection".

## Injection

- All targets are resolved once, from the clean raw data: D27 first, then catalog order. A subject is never reused, and the subject
  that D22 copies from also counts as used.
- A target with no subject, or a change that would leave the value as it was, stops the run with an error.
- D23: scores are lowered to 1, from the last item backwards, until exactly two items are 2 or 3.
- D25: the bottle is the V3 bottle of the first unassigned randomization number of the other arm at the same site.
- D16: the catalog says "leave AESDTH = N". AESDTH is blank in the clean data (collected only when AESER = Y), and it stays blank.

### Variables changed by each SDTM-stage defect

A defect at the SDTM stage changes every variable that the same mapping step would write, as a real programming error would: the
wrong value is written, and the variables that the same domain derives from it are recalculated with the existing mapping
functions. Other domains are separate steps and do not change. Reason: a change in one variable alone creates an internal
inconsistency that a real error would not, and CORE would get credit for the injection method, not for the error.

The injection log marks each change with ROLE = seeded (a variable the catalog lists) or derived (a consequence).

| Defect | Variables that change | Why |
|---|---|---|
| D09 | AESEV | Copied from one raw field; nothing is derived from it |
| D10 | AESTDTC; AESTDY and EPOCH become null | Both are derived from the AESTDTC text, and the mapping accepts only a complete ISO date |
| D11 | USUBJID; AESTDY, AEENDY and EPOCH become null; AESEQ renumbered | The new USUBJID has no DM dates to derive from. AESEQ is numbered within USUBJID, so the other AEs of the original subject are renumbered |
| D12 | AESEQ | Numbering is the last step; nothing depends on it |
| D13 | SEX | Copied; nothing is derived from it |
| D14 | ARMCD, ARM, ACTARMCD, ACTARM become null | All four come from the same arm value. ARMNRS comes from DS and stays null |
| D15 | VSORRESU, VSSTRESU | The standard unit is a copy of the collected unit |
| D16 | AEOUT | Copied; AESER and AESDTH come from their own raw fields |
| D17 | AELLT, AELLTCD, AEDECOD, AEPTCD, AEHLT, AEHLTCD, AEHLGT, AEHLGTCD, AEBODSYS, AEBDSYCD, AESOC, AESOCCD | One dictionary lookup writes them all. From AEHLGT on, both terms have the same values, so the log does not show them |
| D18 | ARMCD, ARM, ACTARMCD, ACTARM | Same arm value. EX is a separate step and keeps the true treatment |
| D24 | QSSTRESC, QSSTRESN | Both hold the derived total. QSORRES is null for the total in the mapping |
| D27 | AESTDTC; AESTDY and EPOCH | Derived from the imputed date |
| D28 | VSDY, on every VS record on or after Day 1 (Day 1 becomes 0) | Nothing is derived from VSDY; EPOCH comes from the visit |

## Credit

A defect gets the first layer that matches.

- **Layer 1:** a query on the same USUBJID, form, field and record. The records are those in QUERIED_DATA; SUPPORTING_DATA does not
  count. A query on a whole record (field `*`) matches any variable of that record. A missing page (D26) matches on USUBJID, form
  and visit. If a defect changed part of the record key, the original and the seeded key both match.
- **Layer 2:** a CORE finding on the same USUBJID, domain, variable and record, after two filters: rules marked "no" in
  `docs/core_findings.md` are ignored, and so are findings already present in the clean baseline (same rule, domain, USUBJID and
  record key). Raw variables are compared by their SDTM names, built at run time from `spec/mapping_spec.csv`.
- **Layer 3:** neither.
- One matching record is enough when a defect covers several.

The column `match_basis` says how a layer-2 credit was reached; the first that applies is shown:

| match_basis | Meaning |
|---|---|
| listed | The finding lists a variable of the catalog entry |
| message | The rule's message names it (`--SEQ` read as AESEQ), although the finding does not list it |
| derived | The finding lists or names only a variable that the log marks as derived, on the seeded record itself |

Results are reported two ways: **inclusive** counts all three; **strict** counts only listed and message.

`in_listing` is informational: the review listings that contain the seeded record of a defect that reached layer 3 (in either count),
or "none". It says that the record is there for a person to read, not that the error is visible.

## False positives

Every query, and every CORE finding left after the same two filters, that matches no defect. Two columns do not change the count:
"same rule as a matched detection" (the rule also detected a defect) and "subject has a defect".

Known limit: if a defect triggers a rule that already fires on the same record in the clean baseline, the finding is not new and
gives no credit.

## Seed sweep

Decided by Federico Pascutti, 2026-12-28, before any sweep run. `make sweep` repeats the whole experiment for a fixed list of seeds
(1 to 20, written in the Makefile). The main result stays the one from seed 20261218.

1. **Not injected:** no subject matches the target, or the change cannot be made or leaves the data as they were. The defect is not
   moved to another subject or record, and the reason is recorded.
2. **Subjects stay used:** when a change cannot be made or has no effect, its subject still counts as used, so the targets of the
   other defects do not move.
3. Every detection count is shown with the number of seeds where that defect was injected.
4. Rules marked "no" in `docs/core_findings.md` are ignored for every seed. Each seed has its own clean baseline.

Readings 1 and 2 were decided after a dry run of the 20 seeds that only resolved the targets and injected the defects, with no edit
checks, no CORE and no scoring. In it, D10 was not injected in 12 seeds (the start date has no zero to remove), D20 in 4 (the two digits
are equal, or the swap gives a leading zero) and D17 in 1 (no randomized completer at site 103 has a headache event).
