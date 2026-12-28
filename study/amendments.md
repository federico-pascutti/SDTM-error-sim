# Amendments to the data validation plan

Changes to study/dvp.yaml after its first commit are recorded here, one entry per change.
A reason may never be "a seeded defect was not detected".

The 2026-12-19 entries come from an expert review of all Phase 1 files. The review took place after a draft of the
defect catalog existed. None of these entries adds a new detection rule: they correct dates, clarify how partial
dates are compared, and state that the review listings run on SDTM data, as the pipeline already said.

| Date | Rule id | Change | Reason | Approved by |
|---|---|---|---|---|
| 2026-12-19 | EC030 | Study period per site: site 103 March-May 2025; sites 101 and 102 September-December 2025 (was March-August 2025 for all) | Protocol corrected: a seasonal allergic rhinitis study must run in each site's pollen season, and March-August is autumn and winter in Argentina and Chile | Federico Pascutti |
| 2026-12-19 | EC032, EC033 | Compare only complete dates | The CRF allows partial AE and MH dates; the rule did not say how to compare them | Federico Pascutti |
| 2026-12-19 | RL001-RL004 | Name SDTM domains and variables; RL003 shows the coded term next to the verbatim term | Listings run on output/seeded/ (pipeline step 8), and a coding review needs the coded term | Federico Pascutti |
| 2026-12-19 | header | External data line mentions the randomization list | The protocol now describes the randomization list as external data | Federico Pascutti |

## Defect injection

Changes to how the targets of defects/catalog.yaml are resolved or changed. The catalog itself is not edited. All entries were
approved before the first run on seeded data.

| Date | Defect | Change | Reason | Approved by |
|---|---|---|---|---|
| 2026-12-28 | D27 | Its target is resolved before all other defects; the rest stay in catalog order | Only two subjects have a partial AE start date, and earlier defects used both; moving targets to other sites (up to 3 moves) did not free one | Federico Pascutti |
| 2026-12-28 | D22 | The subject whose demographics are copied also counts as used | Both subjects of the duplicate pair belong to this defect, and every defect is on a different subject | Federico Pascutti |
| 2026-12-28 | D28 | VSDY changes on every VS record on or after Day 1, not only after Day 1 | A real error in the study day formula also affects Day 1, which becomes 0 | Federico Pascutti |
