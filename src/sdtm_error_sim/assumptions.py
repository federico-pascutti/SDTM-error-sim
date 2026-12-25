"""Simulation assumptions: choices made to produce plausible data.

None of these values is a protocol fact or an epidemiological estimate. Protocol facts are in
study/protocol_summary.md and are named in generate_raw.py with their section number.
"""

from typing import NamedTuple

# ---------------------------------------------------------------- visits
# Days away from the target day of each visit, with weights in percent: mostly near the target, rarely at the edges.
VISIT_OFFSET_WEIGHTS = {
    "V1": {-2: 5, -1: 20, 0: 50, 1: 20, 2: 5},
    "V3": {-3: 3, -2: 7, -1: 20, 0: 40, 1: 20, 2: 7, 3: 3},
    "V4": {-3: 3, -2: 7, -1: 20, 0: 40, 1: 20, 2: 7, 3: 3},
}
# Study days (first, last) on which the subject with the adverse event stops: before the V3 window.
STOP_DAYS_ADVERSE_EVENT = (6, 10)
# Study days (first, last) on which the subject who withdraws stops: after the V3 window and before the V4 window.
STOP_DAYS_WITHDRAWAL = (20, 25)

# ---------------------------------------------------------------- randomization list and bottles
# Unused blocks at the end of each site's list, as a list is produced with more places than subjects.
SPARE_BLOCKS = 1
# Randomization number: site number plus a three-digit sequence.
RANDNO_FORMAT = "{site}{n:03d}"
# Double-blind bottle number: one sequence for the whole study, so the number says nothing about the arm.
BOTTLE_FORMAT = "B{n:04d}"
# Run-in placebo bottle number: its own sequence, outside the randomization list.
RUN_IN_BOTTLE_FORMAT = "R{n:04d}"
# Percent of the days in an interval on which the tablet was taken (lowest, highest).
COMPLIANCE_PERCENT = (85, 100)

# ---------------------------------------------------------------- demographics
# Percent of subjects of each sex.
SEX_WEIGHTS = {"F": 50, "M": 50}
# Percent of each ethnicity per site: almost always Hispanic or Latino.
ETHNIC_WEIGHTS = {
    "101": {"HISPANIC OR LATINO": 94, "NOT HISPANIC OR LATINO": 4, "NOT REPORTED": 2},
    "102": {"HISPANIC OR LATINO": 95, "NOT HISPANIC OR LATINO": 3, "NOT REPORTED": 2},
    "103": {"HISPANIC OR LATINO": 96, "NOT HISPANIC OR LATINO": 2, "NOT REPORTED": 2},
}
# Percent of each race per site: AMERICAN INDIAN OR ALASKA NATIVE needs tribal affiliation or community attachment.
RACE_WEIGHTS = {
    "101": {
        "WHITE": 89,
        "AMERICAN INDIAN OR ALASKA NATIVE": 3,
        "ASIAN": 2,
        "BLACK OR AFRICAN AMERICAN": 1,
        "NOT REPORTED": 5,
    },
    "102": {
        "WHITE": 85,
        "AMERICAN INDIAN OR ALASKA NATIVE": 8,
        "ASIAN": 1,
        "BLACK OR AFRICAN AMERICAN": 1,
        "NOT REPORTED": 5,
    },
    "103": {
        "WHITE": 82,
        "AMERICAN INDIAN OR ALASKA NATIVE": 10,
        "ASIAN": 1,
        "BLACK OR AFRICAN AMERICAN": 2,
        "NOT REPORTED": 5,
    },
}

# ---------------------------------------------------------------- vital signs
# Lowest and highest value of each vital sign; values near the middle are more frequent.
SYSBP_RANGE = (100, 145)
DIABP_RANGE = (62, 92)
PULSE_RANGE = (58, 95)
TEMP_RANGE = (36.0, 37.4)
# Height in cm by sex (lowest, highest).
HEIGHT_RANGE = {"F": (150, 172), "M": (162, 188)}
# Body mass index (lowest, highest); weight is computed from it and the height, so the two agree.
BMI_RANGE = (19.0, 30.0)

# ---------------------------------------------------------------- TNSS
# Number of items scored 2 or 3 when criterion I5 is met, with weights in percent.
TNSS_ITEMS_MET_WEIGHTS = {3: 40, 4: 60}
# Number of items scored 2 or 3 when criterion I5 is not met.
TNSS_ITEMS_NOT_MET = 2
# Points that each item falls from baseline at later visits, with weights in percent, by arm.
TNSS_FALL_WEIGHTS = {
    "FICT-001 10 mg": {0: 35, 1: 45, 2: 20},
    "PLACEBO": {0: 55, 1: 35, 2: 10},
}

# ---------------------------------------------------------------- medical history
# Every subject has this ongoing condition (criterion I3).
SAR_TERM = "rinitis alérgica estacional"
# Years since the seasonal allergic rhinitis started (lowest, highest); the protocol minimum is 2.
SAR_YEARS = (2, 14)
# Number of other conditions per subject, with weights in percent.
OTHER_MH_COUNT_WEIGHTS = {0: 40, 1: 40, 2: 20}
# Number of medical history start dates recorded as partial.
PARTIAL_MH_DATES = 3


class Condition(NamedTuple):
    term: str  # as the site writes it
    weight: int  # relative frequency
    min_onset_age: int  # youngest age at which it starts
    ongoing: bool  # ongoing at consent, or resolved before it


# Other medical history; no term repeats an adverse event term.
OTHER_CONDITIONS = (
    Condition("hipertensión arterial", 20, 35, True),
    Condition("hipotiroidismo", 12, 25, True),
    Condition("diabetes mellitus tipo 2", 8, 40, True),
    Condition("dislipemia", 15, 35, True),
    Condition("dermatitis atópica", 10, 5, True),
    Condition("miopía", 12, 10, True),
    Condition("apendicitis", 8, 10, False),
    Condition("gastritis", 8, 16, False),
    Condition("neumonía", 6, 10, False),
    Condition("fractura de radio", 6, 8, False),
)
# Days from the start of a condition to consent (lowest, highest).
MH_DAYS_BEFORE_CONSENT = (180, 3650)
# Duration in days of a resolved condition (lowest, highest); shorter than the minimum above, so it ends before consent.
MH_RESOLVED_DURATION = (5, 60)

# ---------------------------------------------------------------- adverse events
# Subjects of each arm (30) by number of adverse events: 50 events on FICT-001 and 39 on placebo.
AE_COUNT_SUBJECTS = {
    "FICT-001 10 mg": {0: 3, 1: 10, 2: 11, 3: 6},
    "PLACEBO": {0: 6, 1: 12, 2: 9, 3: 3},
}
# Term of the event that leads to the discontinuation for an adverse event.
WITHDRAWAL_AE_TERM = "somnolencia"
# Number of events with each of the two main terms, by arm; a subject has each term at most once.
AE_MAIN_TERM_COUNTS = {
    "FICT-001 10 mg": {"somnolencia": 14, "cefalea": 12},
    "PLACEBO": {"somnolencia": 7, "cefalea": 9},
}
# Other terms with their relative frequency.
AE_OTHER_TERM_WEIGHTS = {
    "sequedad de boca": 20,
    "fatiga": 18,
    "mareo": 15,
    "náuseas": 14,
    "faringitis": 12,
    "dolor abdominal": 8,
    "diarrea": 7,
    "dolor lumbar": 6,
}
# Percent of events on or after Day 1 that the investigator relates to the study drug; run-in events are not related.
AE_RELATED_PERCENT = {
    "somnolencia": 75,
    "cefalea": 40,
    "sequedad de boca": 70,
    "fatiga": 50,
    "mareo": 50,
    "náuseas": 35,
    "faringitis": 0,
    "dolor abdominal": 20,
    "diarrea": 15,
    "dolor lumbar": 0,
}
# Percent of events that start during the run-in.
AE_RUN_IN_PERCENT = 10
# Days from the start to the end of an event (lowest, highest); an event that outlasts the last visit is ongoing.
AE_DURATION = (0, 10)
# Severity of the events, with weights in percent.
AE_SEVERITY_WEIGHTS = {"MILD": 65, "MODERATE": 31, "SEVERE": 4}
# Outcome of the events that are ongoing at the last visit, with weights in percent.
AE_ONGOING_OUTCOME_WEIGHTS = {"RECOVERING/RESOLVING": 60, "NOT RECOVERED/NOT RESOLVED": 40}
# Number of adverse event start dates recorded as partial, each in a different subject.
PARTIAL_AE_DATES = 2


# ---------------------------------------------------------------- medications
class Medication(NamedTuple):
    name: str  # as the site writes it
    dose: str
    unit: str
    frequency: str
    route: str


# Medications for each ongoing chronic condition; one is drawn for every subject who has the condition.
CHRONIC_CM = {
    "hipertensión arterial": (
        Medication("enalapril", "10", "mg", "BID", "ORAL"),
        Medication("losartán", "50", "mg", "QD", "ORAL"),
    ),
    "hipotiroidismo": (Medication("levotiroxina", "0.075", "mg", "QD", "ORAL"),),
    "diabetes mellitus tipo 2": (Medication("metformina", "850", "mg", "BID", "ORAL"),),
    "dislipemia": (Medication("atorvastatina", "20", "mg", "QD", "ORAL"),),
}
_PARACETAMOL = Medication("paracetamol", "500", "mg", "PRN", "ORAL")
_IBUPROFENO = Medication("ibuprofeno", "400", "mg", "PRN", "ORAL")
# Medications for each adverse event term that may be treated; only events with complete dates are treated.
ACUTE_CM = {
    "cefalea": (_PARACETAMOL, _IBUPROFENO),
    "faringitis": (_PARACETAMOL, _IBUPROFENO),
    "dolor lumbar": (_PARACETAMOL, _IBUPROFENO),
}
# Percent of those events that are treated.
ACUTE_CM_PERCENT = 70
# Prohibited medication of the screen failure for criterion E2, taken for the seasonal allergic rhinitis.
E2_PROHIBITED_CM = Medication("loratadina", "10", "mg", "QD", "ORAL")
# Days from the last dose of that medication to V1 (lowest, highest); inside its 10-day washout.
E2_DAYS_BEFORE_V1 = (3, 8)
# Days that the subject took that medication (lowest, highest).
E2_DURATION = (5, 20)

# ---------------------------------------------------------------- queries
# The system clock is never used, so two runs give the same files.
# Date on which every query is opened: the day after the data cutoff.
QUERY_OPENED_DATE = "01-JAN-2026"
# Date on which every query is answered, the data are corrected and the query is closed.
QUERY_ANSWERED_DATE = "08-JAN-2026"
# Who opens and who answers the queries: roles, never names.
QUERY_OPENED_BY = "Data management"
QUERY_ANSWERED_BY = "Site {site} study coordinator"
