"""Write the clean raw study: one CSV per EDC form and the randomization list.

Protocol facts (study/protocol_summary.md) are the constants below and hold for any seed. Every other choice comes
from assumptions.py. Column names and their order come from study/crf_spec.csv.
"""

import argparse
import csv
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from sdtm_error_sim import assumptions as sim
from sdtm_error_sim.dates import (
    age_at,
    date_for_study_day,
    day1_for_study_day,
    format_partial,
    format_raw,
    study_day,
    years_before,
)

DEFAULT_SEED = 20261218
CRF_SPEC = Path(__file__).resolve().parents[2] / "study" / "crf_spec.csv"
FORMS = ("DM", "DS", "IE", "MH", "VS", "QS", "DA", "EX", "AE", "CM")

# ---------------------------------------------------------------- protocol facts
STUDYID = "FICT-RHI-201"  # section 1
ACTIVE, PLACEBO = "FICT-001 10 mg", "PLACEBO"  # section 1
BLOCK_ARMS = (ACTIVE, ACTIVE, PLACEBO, PLACEBO)  # section 1: 1:1 in blocks of 4 within each site
SITE_PERIODS = {  # section 1
    "101": (date(2025, 9, 1), date(2025, 12, 31)),
    "102": (date(2025, 9, 1), date(2025, 12, 31)),
    "103": (date(2025, 3, 1), date(2025, 5, 31)),
}
VISIT_WINDOWS = {"V1": (-9, -7, -5), "V3": (12, 15, 18), "V4": (26, 29, 32)}  # section 2: first, target, last day
RUN_IN_TABLETS = 14  # section 3
DOUBLE_BLIND_TABLETS = 28  # section 3
AGE_RANGE = (18, 65)  # section 4, I2
TNSS_ITEMS = ("TNSS01", "TNSS02", "TNSS03", "TNSS04")  # section 5
SCREENED = {"101": 22, "102": 21, "103": 21}  # section 11
SCREEN_FAILURES = {  # section 11: visit, criterion category, criterion
    ("101", "004"): ("V1", "INCLUSION", "I5"),
    ("101", "015"): ("V2", "INCLUSION", "I5"),
    ("102", "009"): ("V1", "INCLUSION", "I4"),
    ("103", "012"): ("V1", "EXCLUSION", "E2"),
}
DISCONTINUED = {  # section 11
    ("102", "006"): "ADVERSE EVENT",
    ("103", "017"): "WITHDRAWAL BY SUBJECT",
}
STOP_DAYS = {
    "ADVERSE EVENT": sim.STOP_DAYS_ADVERSE_EVENT,
    "WITHDRAWAL BY SUBJECT": sim.STOP_DAYS_WITHDRAWAL,
}

Row = dict[str, str]


@dataclass
class Subject:
    site: str
    subjid: str
    visits: dict[str, date]  # visits attended, in order
    arm: str = ""  # blank for screen failures
    bottles: dict[str, str] = field(default_factory=dict)  # double-blind bottle dispensed at V2 and V3
    age: int = 0
    sex: str = ""
    conditions: list["MedicalHistory"] = field(default_factory=list)
    events: list["AdverseEvent"] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, str]:
        return self.site, self.subjid

    @property
    def consent(self) -> date:
        return self.visits["V1"]

    @property
    def last_visit(self) -> date:
        return max(self.visits.values())

    @property
    def failure(self) -> tuple[str, str, str] | None:
        return SCREEN_FAILURES.get(self.key)

    @property
    def stop_reason(self) -> str | None:
        return DISCONTINUED.get(self.key)


@dataclass
class MedicalHistory:
    term: str
    start: date
    end: date | None  # None when ongoing
    partial: bool = False


@dataclass
class AdverseEvent:
    term: str
    start: date
    end: date | None  # None when ongoing
    severity: str
    related: bool
    outcome: str
    partial: bool = False
    withdrawn: bool = False


# ---------------------------------------------------------------- random helpers
def pick(rng: random.Random, weights: dict):
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def chance(rng: random.Random, percent: int) -> bool:
    return rng.randrange(100) < percent


def random_date(rng: random.Random, first: date, last: date) -> date:
    return first + timedelta(days=rng.randint(0, (last - first).days))


def central_value(rng: random.Random, limits: tuple[float, float], decimals: int = 0) -> float:
    """A value inside the limits, more often near the middle."""
    return round(rng.triangular(*limits), decimals)


# ---------------------------------------------------------------- subjects, visits and randomization
def draw_visit_day(rng: random.Random, visit: str) -> int:
    first, target, last = VISIT_WINDOWS[visit]
    day = target + pick(rng, sim.VISIT_OFFSET_WEIGHTS[visit])
    if not first <= day <= last:
        raise ValueError(f"{visit} day {day} is outside its window")
    return day


def draw_visits(rng: random.Random, key: tuple[str, str], v1: date) -> dict[str, date]:
    visits = {"V1": v1}
    if key in SCREEN_FAILURES and SCREEN_FAILURES[key][0] == "V1":
        return visits
    day1 = day1_for_study_day(v1, draw_visit_day(rng, "V1"))
    visits["V2"] = day1
    if key in SCREEN_FAILURES:
        return visits
    v3 = date_for_study_day(day1, draw_visit_day(rng, "V3"))
    if key in DISCONTINUED:
        stop = date_for_study_day(day1, rng.randint(*STOP_DAYS[DISCONTINUED[key]]))
        if stop > v3:
            visits["V3"] = v3
        visits["ET"] = stop
    else:
        visits["V3"] = v3
        visits["V4"] = date_for_study_day(day1, draw_visit_day(rng, "V4"))
    return visits


def make_subjects(rng: random.Random) -> list[Subject]:
    subjects = []
    for site, (period_start, period_end) in SITE_PERIODS.items():
        # The last possible V1 still leaves room for the longest run-in and the last day of the V4 window.
        latest_day1 = day1_for_study_day(period_end, VISIT_WINDOWS["V4"][2])
        latest_v1 = date_for_study_day(latest_day1, VISIT_WINDOWS["V1"][0])
        # Subject numbers follow the order of screening.
        v1_dates = sorted(random_date(rng, period_start, latest_v1) for _ in range(SCREENED[site]))
        for number, v1 in enumerate(v1_dates, start=1):
            subjid = f"{number:03d}"
            subjects.append(Subject(site, subjid, draw_visits(rng, (site, subjid), v1)))
    return subjects


def randomize(rng: random.Random, subjects: list[Subject]) -> list[Row]:
    """Assign arms and bottles, and return the rows of the randomization list."""
    rows = []
    for site in SITE_PERIODS:
        waiting = [s for s in subjects if s.site == site and s.failure is None]
        blocks = len(waiting) // len(BLOCK_ARMS) + sim.SPARE_BLOCKS
        place = 0
        for block in range(1, blocks + 1):
            for arm in rng.sample(BLOCK_ARMS, len(BLOCK_ARMS)):
                place += 1
                bottle = 2 * len(rows)
                row = {
                    "STUDYID": STUDYID,
                    "SITEID": site,
                    "RANDNO": sim.RANDNO_FORMAT.format(site=site, n=place),
                    "BLOCK": str(block),
                    "ARM": arm,
                    "BOTTLE_V2": sim.BOTTLE_FORMAT.format(n=bottle + 1),
                    "BOTTLE_V3": sim.BOTTLE_FORMAT.format(n=bottle + 2),
                    "SUBJID": "",
                }
                if waiting:
                    subject = waiting.pop(0)
                    subject.arm = arm
                    subject.bottles = {"V2": row["BOTTLE_V2"], "V3": row["BOTTLE_V3"]}
                    row["SUBJID"] = subject.subjid
                rows.append(row)
    return rows


# ---------------------------------------------------------------- medical history
def draw_medical_history(rng: random.Random, subject: Subject) -> list[MedicalHistory]:
    consent = subject.consent
    latest, earliest = sim.SAR_YEARS
    sar_start = random_date(rng, years_before(consent, earliest), years_before(consent, latest))
    history = [MedicalHistory(sim.SAR_TERM, sar_start, None)]
    possible = {c: c.weight for c in sim.OTHER_CONDITIONS if subject.age > c.min_onset_age}
    for _ in range(pick(rng, sim.OTHER_MH_COUNT_WEIGHTS)):
        condition = pick(rng, possible)
        del possible[condition]
        latest, earliest = sim.MH_DAYS_BEFORE_CONSENT
        first_day = max(
            consent - timedelta(days=earliest),
            years_before(consent, subject.age - condition.min_onset_age),
        )
        start = random_date(rng, first_day, consent - timedelta(days=latest))
        end = None if condition.ongoing else start + timedelta(days=rng.randint(*sim.MH_RESOLVED_DURATION))
        history.append(MedicalHistory(condition.term, start, end))
    return sorted(history, key=lambda c: (c.start, c.term))


# ---------------------------------------------------------------- adverse events
def first_of_next_month(d: date) -> date:
    return (d.replace(day=1) + timedelta(days=32)).replace(day=1)


def choose_partial_ae_subjects(rng: random.Random, subjects: list[Subject]) -> list[Subject]:
    """Completers for whom the month after consent starts on or before the last visit."""
    possible = [s for s in subjects if "V4" in s.visits and first_of_next_month(s.consent) <= s.last_visit]
    if len(possible) < sim.PARTIAL_AE_DATES:
        raise ValueError("not enough completers for the partial adverse event dates")
    return rng.sample(possible, sim.PARTIAL_AE_DATES)


def draw_ae_terms(rng: random.Random, arm: str, subjects: list[Subject], need_event: list[Subject]) -> dict:
    """Terms of each subject of one arm; the totals per arm are fixed, so they do not depend on the seed."""
    counts = [n for n, times in sim.AE_COUNT_SUBJECTS[arm].items() for _ in range(times)]
    if len(counts) != len(subjects):
        raise ValueError(f"AE_COUNT_SUBJECTS does not match the number of subjects on {arm}")
    # Subjects who must have an event receive one of the non-zero counts.
    needed = [s for s in subjects if s in need_event]
    others = [s for s in subjects if s not in need_event]
    non_zero = [n for n in counts if n > 0]
    rng.shuffle(non_zero)
    rest = non_zero[len(needed):] + [n for n in counts if n == 0]
    rng.shuffle(rest)
    number = {s.key: n for s, n in zip(needed + others, non_zero[: len(needed)] + rest)}

    terms = {s.key: [] for s in subjects}
    slots = [s.key for s in subjects for _ in range(number[s.key])]
    rng.shuffle(slots)
    # The subject withdrawn for an adverse event comes first, so that subject always gets its term.
    slots.sort(key=lambda key: DISCONTINUED.get(key) != "ADVERSE EVENT")
    for term, total in sorted(
        sim.AE_MAIN_TERM_COUNTS[arm].items(), key=lambda item: item[0] != sim.WITHDRAWAL_AE_TERM
    ):
        for _ in range(total):
            key = next(k for k in slots if term not in terms[k])
            slots.remove(key)
            terms[key].append(term)
    for key in slots:
        weights = {t: w for t, w in sim.AE_OTHER_TERM_WEIGHTS.items() if t not in terms[key]}
        terms[key].append(pick(rng, weights))
    return terms


def draw_event(rng: random.Random, subject: Subject, term: str, partial: bool) -> AdverseEvent:
    day1, last_visit = subject.visits["V2"], subject.last_visit
    if subject.stop_reason == "ADVERSE EVENT" and term == sim.WITHDRAWAL_AE_TERM:
        start = random_date(rng, day1, last_visit - timedelta(days=1))
        return AdverseEvent(term, start, None, "SEVERE", True, "RECOVERING/RESOLVING", withdrawn=True)
    if partial:
        month_start = first_of_next_month(subject.consent)
        month_end = first_of_next_month(month_start) - timedelta(days=1)
        start = random_date(rng, month_start, min(month_end, last_visit))
    elif chance(rng, sim.AE_RUN_IN_PERCENT):
        start = random_date(rng, subject.consent, day1 - timedelta(days=1))
    else:
        start = random_date(rng, day1, last_visit)
    end = start + timedelta(days=rng.randint(*sim.AE_DURATION))
    if end > last_visit:
        end, outcome = None, pick(rng, sim.AE_ONGOING_OUTCOME_WEIGHTS)
    else:
        outcome = "RECOVERED/RESOLVED"
    severity = pick(rng, sim.AE_SEVERITY_WEIGHTS)
    related = start >= day1 and chance(rng, sim.AE_RELATED_PERCENT[term])
    return AdverseEvent(term, start, end, severity, related, outcome, partial=partial)


def add_adverse_events(rng: random.Random, subjects: list[Subject]) -> None:
    partial_subjects = choose_partial_ae_subjects(rng, subjects)
    need_event = partial_subjects + [s for s in subjects if s.stop_reason == "ADVERSE EVENT"]
    terms = {}
    for arm in (ACTIVE, PLACEBO):
        terms.update(draw_ae_terms(rng, arm, [s for s in subjects if s.arm == arm], need_event))
    for subject in subjects:
        for index, term in enumerate(terms.get(subject.key, [])):
            partial = index == 0 and subject in partial_subjects
            subject.events.append(draw_event(rng, subject, term, partial))
        # A partial date sorts as the first day of its month, as the site cannot know more than that.
        subject.events.sort(key=lambda e: (e.start.replace(day=1) if e.partial else e.start, e.term))


# ---------------------------------------------------------------- forms
def raw_date(d: date, partial: bool = False) -> str:
    return format_partial(d.year, d.month) if partial else format_raw(d)


def dm_rows(rng: random.Random, subject: Subject) -> list[Row]:
    birth = years_before(subject.consent, subject.age) - timedelta(days=rng.randint(0, 364))
    if age_at(birth, subject.consent) != subject.age:
        raise ValueError(f"birth date {birth} does not give age {subject.age}")
    return [
        {
            "BRTHDAT": format_raw(birth),
            "SEX": subject.sex,
            "ETHNIC": pick(rng, sim.ETHNIC_WEIGHTS[subject.site]),
            "RACE": pick(rng, sim.RACE_WEIGHTS[subject.site]),
        }
    ]


def ds_rows(subject: Subject) -> list[Row]:
    events = [("V1", "PROTOCOL MILESTONE", "INFORMED CONSENT OBTAINED")]
    if subject.failure:
        events.append((subject.failure[0], "DISPOSITION EVENT", "SCREEN FAILURE"))
    else:
        events.append(("V2", "PROTOCOL MILESTONE", "RANDOMIZED"))
        if subject.stop_reason:
            events.append(("ET", "DISPOSITION EVENT", subject.stop_reason))
        else:
            events.append(("V4", "DISPOSITION EVENT", "COMPLETED"))
    return [
        {
            "VISIT": visit,
            "DSCAT": category,
            "DSDECOD": decod,
            "DSTERM": decod,
            "DSSTDAT": format_raw(subject.visits[visit]),
        }
        for visit, category, decod in events
    ]


def ie_rows(subject: Subject) -> list[Row]:
    rows = []
    for visit in ("V1", "V2"):
        if visit not in subject.visits:
            continue
        row = {"VISIT": visit, "IEDAT": format_raw(subject.visits[visit]), "IEYN": "Y"}
        if subject.failure and subject.failure[0] == visit:
            row.update(IEYN="N", IECAT=subject.failure[1], IETESTCD=subject.failure[2])
        rows.append(row)
    return rows


def mh_rows(subject: Subject) -> list[Row]:
    return [
        {
            "MHSPID": str(number),
            "MHTERM": condition.term,
            "MHSTDAT": raw_date(condition.start, condition.partial),
            "MHONGO": "N" if condition.end else "Y",
            "MHENDAT": format_raw(condition.end) if condition.end else "",
        }
        for number, condition in enumerate(subject.conditions, start=1)
    ]


def vs_rows(rng: random.Random, subject: Subject) -> list[Row]:
    rows = []
    for visit, visit_date in subject.visits.items():
        results = [
            ("SYSBP", central_value(rng, sim.SYSBP_RANGE), "mmHg", "SITTING"),
            ("DIABP", central_value(rng, sim.DIABP_RANGE), "mmHg", "SITTING"),
            ("PULSE", central_value(rng, sim.PULSE_RANGE), "beats/min", "SITTING"),
            ("TEMP", central_value(rng, sim.TEMP_RANGE, 1), "C", ""),
        ]
        if visit == "V1":
            height = central_value(rng, sim.HEIGHT_RANGE[subject.sex])
            weight = round(rng.triangular(*sim.BMI_RANGE) * (height / 100) ** 2, 1)
            results += [("HEIGHT", height, "cm", ""), ("WEIGHT", weight, "kg", "")]
        for test, value, unit, position in results:
            rows.append(
                {
                    "VISIT": visit,
                    "VSDAT": format_raw(visit_date),
                    "VSTESTCD": test,
                    "VSORRES": f"{value:.1f}" if test in ("TEMP", "WEIGHT") else f"{value:.0f}",
                    "VSORRESU": unit,
                    "VSPOS": position,
                }
            )
    return rows


def screening_scores(rng: random.Random, meets_i5: bool) -> list[int]:
    high = pick(rng, sim.TNSS_ITEMS_MET_WEIGHTS) if meets_i5 else sim.TNSS_ITEMS_NOT_MET
    high_items = rng.sample(range(len(TNSS_ITEMS)), high)
    return [rng.randint(2, 3) if item in high_items else rng.randint(0, 1) for item in range(len(TNSS_ITEMS))]


def qs_rows(rng: random.Random, subject: Subject) -> list[Row]:
    rows = []
    baseline = []
    for visit, visit_date in subject.visits.items():
        if visit in ("V1", "V2"):
            fails_i5 = subject.failure is not None and subject.failure[0] == visit and subject.failure[2] == "I5"
            scores = baseline = screening_scores(rng, not fails_i5)
        else:
            scores = [max(0, score - pick(rng, sim.TNSS_FALL_WEIGHTS[subject.arm])) for score in baseline]
        rows += [
            {"VISIT": visit, "QSDAT": format_raw(visit_date), "QSTESTCD": item, "QSORRES": str(score)}
            for item, score in zip(TNSS_ITEMS, scores)
        ]
    return rows


def dosing_intervals(subject: Subject) -> list[tuple[str, str, date, date]]:
    """Visit that opens each interval, visit that closes it, first dose and last dose."""
    names = list(subject.visits)
    intervals = []
    for opening, closing in zip(names, names[1:]):
        # The tablet of a visit day comes from the new bottle; at ET there is none, so that day closes the interval.
        last_dose = subject.visits[closing] - timedelta(days=0 if closing == "ET" else 1)
        intervals.append((opening, closing, subject.visits[opening], last_dose))
    return intervals


def da_rows(rng: random.Random, subject: Subject, run_in_bottle: str) -> list[Row]:
    def row(visit: str, test: str, tablets: int, bottle: str) -> Row:
        return {
            "VISIT": visit,
            "DADAT": format_raw(subject.visits[visit]),
            "DATESTCD": test,
            "DAORRES": str(tablets),
            "DAORRESU": "TABLET",
            "DAREFID": bottle,
        }

    rows = []
    for opening, closing, first_dose, last_dose in dosing_intervals(subject):
        dispensed = RUN_IN_TABLETS if opening == "V1" else DOUBLE_BLIND_TABLETS
        bottle = run_in_bottle if opening == "V1" else subject.bottles[opening]
        days = study_day(last_dose, first_dose)
        lowest, highest = sim.COMPLIANCE_PERCENT
        # Whole tablets: the lower limit is rounded up and the upper limit down, so compliance stays in the range.
        taken = rng.randint(-(-days * lowest // 100), days * highest // 100)
        rows.append(row(opening, "DISPAMT", dispensed, bottle))
        rows.append(row(closing, "RETAMT", dispensed - taken, bottle))
    return rows


def ex_rows(subject: Subject) -> list[Row]:
    return [
        {
            "VISIT": closing,
            "EXSTDAT": format_raw(first_dose),
            "EXENDAT": format_raw(last_dose),
            "EXDOSE": "1",
            "EXDOSU": "TABLET",
            "EXDOSFRQ": "QD",
            "EXROUTE": "ORAL",
        }
        for _, closing, first_dose, last_dose in dosing_intervals(subject)
    ]


def ae_rows(subject: Subject) -> list[Row]:
    return [
        {
            "AESPID": str(number),
            "AETERM": event.term,
            "AESTDAT": raw_date(event.start, event.partial),
            "AEONGO": "N" if event.end else "Y",
            "AEENDAT": format_raw(event.end) if event.end else "",
            "AESEV": event.severity,
            "AESER": "N",
            "AEREL": "RELATED" if event.related else "NOT RELATED",
            "AEACN": "DRUG WITHDRAWN" if event.withdrawn else "DOSE NOT CHANGED",
            "AEOUT": event.outcome,
        }
        for number, event in enumerate(subject.events, start=1)
    ]


def cm_rows(rng: random.Random, subject: Subject) -> list[Row]:
    v1 = subject.visits["V1"]
    taken = []  # medication, indication, start, end
    for condition in subject.conditions:
        if condition.end is None and condition.term in sim.CHRONIC_CM:
            medication = rng.choice(sim.CHRONIC_CM[condition.term])
            # With a partial start, the treatment starts after the recorded month, so the order is certain.
            earliest = (
                first_of_next_month(condition.start) if condition.partial else condition.start + timedelta(days=1)
            )
            taken.append((medication, condition.term, random_date(rng, earliest, v1 - timedelta(days=1)), None))
    if subject.failure and subject.failure[2] == "E2":
        end = v1 - timedelta(days=rng.randint(*sim.E2_DAYS_BEFORE_V1))
        start = end - timedelta(days=rng.randint(*sim.E2_DURATION) - 1)
        taken.append((sim.E2_PROHIBITED_CM, sim.SAR_TERM, start, end))
    for event in subject.events:
        treatable = event.term in sim.ACUTE_CM and event.end is not None and not event.partial
        if treatable and chance(rng, sim.ACUTE_CM_PERCENT):
            start = random_date(rng, event.start, event.end)
            medication = rng.choice(sim.ACUTE_CM[event.term])
            taken.append((medication, event.term, start, random_date(rng, start, event.end)))
    taken.sort(key=lambda t: (t[2], t[0].name))
    return [
        {
            "CMSPID": str(number),
            "CMTRT": medication.name,
            "CMINDC": indication,
            "CMDSTXT": medication.dose,
            "CMDOSU": medication.unit,
            "CMDOSFRQ": medication.frequency,
            "CMROUTE": medication.route,
            "CMSTDAT": format_raw(start),
            "CMONGO": "N" if end else "Y",
            "CMENDAT": format_raw(end) if end else "",
        }
        for number, (medication, indication, start, end) in enumerate(taken, start=1)
    ]


# ---------------------------------------------------------------- study and files
def generate(seed: int) -> tuple[dict[str, list[Row]], list[Row]]:
    """Return the rows of each form and the rows of the randomization list."""
    rng = random.Random(seed)
    subjects = make_subjects(rng)
    randomization = randomize(rng, subjects)
    for subject in subjects:
        subject.age = rng.randint(*AGE_RANGE)
        subject.sex = pick(rng, sim.SEX_WEIGHTS)
        subject.conditions = draw_medical_history(rng, subject)
    for condition in rng.sample([c for s in subjects for c in s.conditions], sim.PARTIAL_MH_DATES):
        condition.partial = True
    add_adverse_events(rng, subjects)

    forms: dict[str, list[Row]] = {form: [] for form in FORMS}
    run_in_bottles = 0
    for subject in subjects:
        run_in_bottle = ""
        if "V2" in subject.visits:
            run_in_bottles += 1
            run_in_bottle = sim.RUN_IN_BOTTLE_FORMAT.format(n=run_in_bottles)
        subject_rows = {
            "DM": dm_rows(rng, subject),
            "DS": ds_rows(subject),
            "IE": ie_rows(subject),
            "MH": mh_rows(subject),
            "VS": vs_rows(rng, subject),
            "QS": qs_rows(rng, subject),
            "DA": da_rows(rng, subject, run_in_bottle),
            "EX": ex_rows(subject),
            "AE": ae_rows(subject),
            "CM": cm_rows(rng, subject),
        }
        keys = {"STUDYID": STUDYID, "SITEID": subject.site, "SUBJID": subject.subjid}
        for form, rows in subject_rows.items():
            forms[form] += [keys | row for row in rows]
    return forms, randomization


def read_columns(spec_path: Path = CRF_SPEC) -> dict[str, list[str]]:
    """Columns of each form, in the order of the CRF specification."""
    columns: dict[str, list[str]] = {form: [] for form in FORMS}
    with spec_path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            names = [name.strip() for name in row["form"].split(";")]
            for form in FORMS if names == ["ALL"] else names:
                columns[form].append(row["field"])
    return columns


def write_csv(path: Path, columns: list[str], rows: list[Row]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, columns, restval="", extrasaction="raise", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_study(out: Path, seed: int = DEFAULT_SEED) -> None:
    forms, randomization = generate(seed)
    for form, columns in read_columns().items():
        write_csv(out / "clean" / f"{form}.csv", columns, forms[form])
    write_csv(out / "randomization_list.csv", list(randomization[0]), randomization)


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the clean raw study.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    write_study(args.out, args.seed)


if __name__ == "__main__":
    main()
