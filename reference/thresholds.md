# Numeric thresholds used by edit checks and review listings

Every numeric limit used in study/dvp.yaml comes from this file. Each limit names its source.
Values are copied from a U.S. federal government work (public domain) and cited.

## Source

FDA, Center for Drug Evaluation and Research (CDER), Biomedical Informatics and Regulatory Review Science (BIRRS) Team.
*Standard Safety Tables and Figures: Integrated Guide.* Version 2.0, April 2025.
Index page: https://www.fda.gov/drugs/development-resources/standard-safety-tables-and-figures-stfs

## A. Values suggestive of a data entry error (action: query)

Source: FDA ST&F Integrated Guide v2.0, Table 60, "Extreme Vital Sign Values Suggestive of Error".
Kahn category: plausibility (atemporal). A value below the low limit or above the high limit opens a query.

| VSTESTCD | Low limit | High limit | Unit |
|---|---|---|---|
| SYSBP | 50 | 400 | mmHg |
| DIABP | 25 | 370 | mmHg |
| PULSE | 10 | 600 | beats/min |
| TEMP | 10 | 50 | C |

These limits are wide on purpose: they flag only values that are almost certainly errors
(for example 1300 instead of 130). The guide bases them on published extreme cases.

## B. Real but clinically notable values (action: listing, no query)

Source: FDA ST&F Integrated Guide v2.0, Tables 36 to 38 (blood pressure categories and hypotension).
The protocol uses the highest categories and the hypotension cutoffs. These values may be real, so they go to a
listing for medical review (layer 3) and never open a query.

| VSTESTCD | Listed when | Unit | Table |
|---|---|---|---|
| SYSBP | >= 180 | mmHg | 36 |
| DIABP | >= 120 | mmHg | 37 |
| SYSBP | < 90 | mmHg | 38 |
| DIABP | < 60 | mmHg | 38 |

## C. No published limit found

| VSTESTCD | Decision |
|---|---|
| HEIGHT | No range rule. Only required, numeric and unit checks. |
| WEIGHT | No range rule. Only required, numeric and unit checks. |

The guide gives no extreme-value limits for height or weight, and no other citable source was found.
Adding a range without a source would break the project rule that every edit check has a source.

## Sources checked and not used

- OHDSI DataQualityDashboard 2.9.1, files OMOP_CDMv5.3_Concept_Level.csv and OMOP_CDMv5.4_Concept_Level.csv
  (checked 2026-12-19): they list approved units for vital-sign concepts but no plausible value limits.
