# CDISC CORE findings on the clean study

CORE runs on the clean SDTM datasets (XPT files) with `make core`. The full reports stay in `output/core/` and are not
committed. All counts below are read from those reports.

- CORE engine 1.0.0, SDTMIG V3.4, controlled terminology sdtmct-2026-09-25
- Random seed 20261218
- Round 0: first run, no fixes. Round 1: after the fixes marked "fixed" below.
- No rule was excluded and no output was filtered.

## Rule status

| Status | Round 0 | Round 1 |
|---|---|---|
| Passed | 268 | 272 |
| Findings reported | 16 | 13 |
| Skipped | 212 | 211 |
| Execution error | 66 | 66 |
| Total | 562 | 562 |

## Findings

- **fixed**: reported in round 0 and absent from round 1.
- **expected**: the data are correct for this study; the reason names the recorded decision.
- **open**: anything else. No finding is open.

**Can credit a defect in Phase 6** is "no" when, in round 1, the rule fires on every record of its dataset, or on the dataset
as a whole, whatever the values. A seeded defect that adds a record would trigger such a rule by itself, and scoring would
wrongly credit CORE. CORE-000110 is also "no": it fires on every derived QS record (all 244 TNSS totals).

| Rule | Domain | Variables | Round 0 | Round 1 | Records in dataset | Class | Reason or fix | Can credit a defect in Phase 6 |
|---|---|---|---|---|---|---|---|---|
| CORE-000110 | QS | QSTESTCD, QSTEST, QSORREF, QSDRVFL, QSSTREFC | 244 | 244 | 1220 | expected | QSSTREFC would hold a reference result, and the protocol defines none for the TNSS. The total is correctly flagged as derived. Decision by Federico Pascutti, 2026-12-25. | no: fires on every derived total whatever the values, so it cannot discriminate |
| CORE-000186 | DM | SUBJID | 63 | 0 | 64 | fixed | SUBJID is now SITEID-raw SUBJID, unique within the study (mapping spec, DM.SUBJID). USUBJID values did not change. | yes |
| CORE-000328 | MH | MHSTDY, MHSTDTC | 1 | 0 | 118 | fixed | MHSTDY added (mapping spec, MH). | yes |
| CORE-000483 | TS | TSPARMCD, TSVCDREF | 1 | 1 | 40 | expected | PCLAS is free text with no code: the drug is fictional (mapping spec, TS PCLAS). | yes |
| CORE-000510 | AE | dataset_name | 1 | 1 | 89 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | CM | dataset_name | 1 | 1 | 34 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | DA | dataset_name | 1 | 1 | 360 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | DM | dataset_name | 1 | 1 | 64 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | DS | dataset_name | 1 | 1 | 188 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | EX | dataset_name | 1 | 1 | 180 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | IE | dataset_name | 1 | 1 | 4 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | MH | dataset_name | 1 | 1 | 118 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | QS | dataset_name | 1 | 1 | 1220 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | TS | dataset_name | 1 | 1 | 40 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000510 | VS | dataset_name | 1 | 1 | 1104 | expected | CORE false positive: no dataset is split, and the rule tests only the length of the name. Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000516 | EX | EXSTDY, EXENDY | 60 | 60 | 180 | expected | The run-in placebo is given before Day 1, so its study days are negative (mapping spec, EXSTDY). | yes: depends on the dates |
| CORE-000701 | AE | EPOCH | 2 | 2 | 89 | expected | EPOCH is null when the start date is partial (mapping spec, AE.EPOCH). | yes |
| CORE-000701 | CM | EPOCH | 18 | 18 | 34 | expected | EPOCH is null for medication started before V1 (mapping spec, CM.EPOCH). | yes |
| CORE-000735 | TS | TSPARMCD, TSVCDREF | 1 | 1 | 40 | expected | The drug is fictional, so no UNII code exists; no real drug codes are used. | yes |
| CORE-000757 | CM | RELREC.FAOBJ, CMDECOD, CMTRT | 34 | 34 | 34 | expected | CORE false positive: the rule compares a Findings About record with its parent, and the study has no FA or RELREC dataset. CM is not coded (mapping spec). Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000757 | EX | RELREC.FAOBJ, EXDECOD, EXTRT | 180 | 180 | 180 | expected | CORE false positive: the rule compares a Findings About record with its parent, and the study has no FA or RELREC dataset. EX has no EXDECOD (mapping spec). Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000766 | MH | RELREC.FAOBJ, MHDECOD, MHTERM | 118 | 118 | 118 | expected | CORE false positive: the rule compares a Findings About record with its parent, and the study has no FA or RELREC dataset. MH is not coded (mapping spec). Decision by Federico Pascutti, 2026-12-25. | no |
| CORE-000776 | MH | MHENDY, MHENDTC | 1 | 0 | 118 | fixed | MHENDY added (mapping spec, MH). | yes |
| CORE-000927 | DM | ARMNRS | 1 | 1 | 64 | expected | Subject 101-015 failed screening after the run-in (protocol section 11): exposed to run-in placebo, never assigned to an arm. | yes |
| CORE-002034 | AE | AETERM, AESTDTC, AETRTEM | 89 | 89 | 89 | expected | SUPP-- datasets and Define-XML are out of scope (decision by Federico Pascutti, 2026-12-24). | no |
| CORE-002055 | EX | EXSTDY, EXENDY | 60 | 60 | 180 | expected | The run-in placebo is given before Day 1, so its study days are negative (mapping spec, EXSTDY). Same check as CORE-000516. | yes: depends on the dates |
| CORE-002056 | AE | $missing_trial_design_domains | 89 | 89 | 89 | expected | Trial design domains other than TS are out of scope. | no |
| CORE-002084 | AE | define.xml | 89 | 89 | 89 | expected | SUPP-- datasets and Define-XML are out of scope (decision by Federico Pascutti, 2026-12-24). | no |

CORE reports study-level rules (CORE-002056, CORE-002084) once per AE record, and dataset-level rules (CORE-000328,
CORE-000510, CORE-000776) once per dataset.

## CORE messages

| Rule | Message |
|---|---|
| CORE-000110 | QSSTREFC is not populated when QSORREF is populated or QSDRVFL is equal to 'Y'. |
| CORE-000186 | SUBJID is not unique within study. |
| CORE-000328 | Study Day of Start of Observation (MHSTDY) variable is missing when Start Date/Time of Observation (MHSTDTC) is present. |
| CORE-000483 | TSPARMCD = PCLAS but TSVCDREF does not equal 'MED-RT'. |
| CORE-000510 | Split dataset name is not 3 or 4 characters in length. |
| CORE-000516 | Negative value of Study Day variable. |
| CORE-000701 | EPOCH is missing for clinical subject-level observation. |
| CORE-000735 | TSVCDREF must be completed with 'UNII' when TSPARMCD = 'COMPTRT', 'CURTRT' or 'TRT'. |
| CORE-000757 | Related record is present in the parent interventions domain dataset with CMDECOD not populated or not present, but FAOBJ is not equal to the CMTRT in the parent domain dataset. / Related record is present in the parent interventions domain dataset with EXDECOD not populated or not present, but FAOBJ is not equal to the EXTRT in the parent domain dataset. |
| CORE-000766 | Related record is present in the parent events domain dataset with MHDECOD not populated or not present, but FAOBJ is not equal to the MHTERM in the parent domain dataset. |
| CORE-000776 | Study Day of End of Observation (MHENDY) variable is missing when End Date/Time of Observation (MHENDTC) is present. |
| CORE-000927 | Subject in interventional study with exposure records in EX dataset is not assigned to an actual treatment. |
| CORE-002034 | Missing treatment-emergent flag (AETRTEM) for the Adverse Event. |
| CORE-002055 | Negative value of Study Day variable. |
| CORE-002056 | At least one Trial Design Dataset is missing. |
| CORE-002084 | Missing Define-XML document. |

## Rules that did not run

These rules are not passes. CORE cannot detect a defect through them.

### Execution errors in round 1 (66 rules)

| Cause | Rules | Rule IDs |
|---|---|---|
| The rule needs a Define-XML file, and there is none (out of scope) | 27 | CORE-000929, CORE-001081, CORE-002000, CORE-002001, CORE-002002, CORE-002003, CORE-002004, CORE-002005, CORE-002006, CORE-002007, CORE-002017, CORE-002018, CORE-002019, CORE-002020, CORE-002021, CORE-002022, CORE-002023, CORE-002024, CORE-002025, CORE-002026, CORE-002027, CORE-002028, CORE-002029, CORE-002030, CORE-002077, CORE-002096, CORE-002107 |
| Rule contains an operator this engine version does not know | 24 | CORE-002008, CORE-002009, CORE-002010, CORE-002011, CORE-002012, CORE-002013, CORE-002014, CORE-002015, CORE-002031, CORE-002047, CORE-002063, CORE-002064, CORE-002065, CORE-002066, CORE-002067, CORE-002068, CORE-002069, CORE-002070, CORE-002071, CORE-002072, CORE-002073, CORE-002074, CORE-002118, CORE-002121 |
| Rule operation or CT attribute unknown to this engine version | 8 | CORE-002041, CORE-002051, CORE-002057, CORE-002060, CORE-002075, CORE-002106, CORE-002117, CORE-002120 |
| Rule type unknown to this engine version | 4 | CORE-000726, CORE-002061, CORE-002093, CORE-002116 |
| Other internal engine error | 3 | CORE-000737, CORE-002058, CORE-002101 |

### Skipped in round 1 (211 rules)

CORE skipped these rules; the report gives no reason.

CORE-000002, CORE-000003, CORE-000004, CORE-000008, CORE-000009, CORE-000014, CORE-000016, CORE-000017,
CORE-000018, CORE-000020, CORE-000027, CORE-000028, CORE-000035, CORE-000036, CORE-000037, CORE-000038,
CORE-000039, CORE-000040, CORE-000042, CORE-000043, CORE-000044, CORE-000047, CORE-000076, CORE-000077,
CORE-000078, CORE-000082, CORE-000085, CORE-000086, CORE-000088, CORE-000089, CORE-000090, CORE-000091,
CORE-000095, CORE-000097, CORE-000099, CORE-000100, CORE-000101, CORE-000102, CORE-000103, CORE-000108,
CORE-000109, CORE-000116, CORE-000117, CORE-000118, CORE-000123, CORE-000129, CORE-000131, CORE-000132,
CORE-000134, CORE-000135, CORE-000136, CORE-000137, CORE-000140, CORE-000142, CORE-000143, CORE-000144,
CORE-000145, CORE-000146, CORE-000151, CORE-000155, CORE-000156, CORE-000157, CORE-000158, CORE-000168,
CORE-000169, CORE-000173, CORE-000177, CORE-000178, CORE-000181, CORE-000183, CORE-000187, CORE-000188,
CORE-000195, CORE-000198, CORE-000202, CORE-000203, CORE-000204, CORE-000206, CORE-000208, CORE-000209,
CORE-000210, CORE-000211, CORE-000214, CORE-000215, CORE-000216, CORE-000217, CORE-000218, CORE-000219,
CORE-000221, CORE-000222, CORE-000225, CORE-000227, CORE-000228, CORE-000229, CORE-000230, CORE-000231,
CORE-000232, CORE-000233, CORE-000234, CORE-000235, CORE-000237, CORE-000240, CORE-000241, CORE-000248,
CORE-000249, CORE-000251, CORE-000256, CORE-000257, CORE-000259, CORE-000260, CORE-000262, CORE-000269,
CORE-000270, CORE-000271, CORE-000289, CORE-000290, CORE-000293, CORE-000295, CORE-000298, CORE-000299,
CORE-000302, CORE-000305, CORE-000337, CORE-000348, CORE-000352, CORE-000357, CORE-000361, CORE-000365,
CORE-000384, CORE-000457, CORE-000484, CORE-000502, CORE-000517, CORE-000518, CORE-000527, CORE-000534,
CORE-000535, CORE-000538, CORE-000541, CORE-000580, CORE-000597, CORE-000612, CORE-000616, CORE-000642,
CORE-000643, CORE-000672, CORE-000675, CORE-000707, CORE-000709, CORE-000710, CORE-000712, CORE-000738,
CORE-000743, CORE-000744, CORE-000745, CORE-000760, CORE-000763, CORE-000767, CORE-000774, CORE-000778,
CORE-000779, CORE-000783, CORE-000784, CORE-000785, CORE-000786, CORE-000845, CORE-000846, CORE-000865,
CORE-000866, CORE-000880, CORE-000889, CORE-000901, CORE-000914, CORE-000916, CORE-000953, CORE-002016,
CORE-002039, CORE-002042, CORE-002043, CORE-002044, CORE-002045, CORE-002046, CORE-002048, CORE-002049,
CORE-002050, CORE-002052, CORE-002053, CORE-002054, CORE-002059, CORE-002062, CORE-002078, CORE-002082,
CORE-002086, CORE-002092, CORE-002094, CORE-002097, CORE-002098, CORE-002103, CORE-002104, CORE-002105,
CORE-002109, CORE-002110, CORE-002111, CORE-002112, CORE-002119, CORE-002122, CORE-002123, CORE-002124,
CORE-002125, CORE-002126, CORE-002127
