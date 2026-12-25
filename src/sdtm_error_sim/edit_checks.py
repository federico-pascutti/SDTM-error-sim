"""Run the edit checks of study/dvp.yaml on one raw study folder and open queries.

python -m sdtm_error_sim.edit_checks --raw data/raw/clean --out output/queries/clean

The conditions in dvp.yaml are written in words, so each rule is one function registered under its rule ID. Forms, fields,
actions and query texts come from dvp.yaml. How each condition is read where the words leave room is recorded in
docs/query_findings.md. Protocol limits are written here, not imported from the generator, so the checks stay independent.
"""

import argparse
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations
from pathlib import Path

import yaml

from sdtm_error_sim import assumptions as sim
from sdtm_error_sim.dates import RawDate, age_at, date_for_study_day, parse_raw, study_day
from sdtm_error_sim.generate_raw import write_csv
from sdtm_error_sim.sdtm.common import read_csv, usubjid

ROOT = Path(__file__).resolve().parents[2]
DVP = ROOT / "study" / "dvp.yaml"
CRF_SPEC = ROOT / "study" / "crf_spec.csv"
THRESHOLDS = ROOT / "reference" / "thresholds.md"
FORMS = ("DM", "DS", "IE", "MH", "VS", "QS", "DA", "EX", "AE", "CM")

# ---------------------------------------------------------------- protocol limits (study/protocol_summary.md)
SITE_PERIODS = {  # section 1
    "101": (date(2025, 9, 1), date(2025, 12, 31)),
    "102": (date(2025, 9, 1), date(2025, 12, 31)),
    "103": (date(2025, 3, 1), date(2025, 5, 31)),
}
VISIT_WINDOWS = {"V1": (-9, -5), "V3": (12, 18), "V4": (26, 32)}  # section 2: first and last study day
LAST_DAY = {"V2": 1, "V3": 18, "V4": 32}  # section 2: last study day of each scheduled visit
AGE_RANGE = (18, 65)  # section 4, I2
TNSS_ITEMS_NEEDED = 3  # section 4, I5
MIN_COMPLIANCE_PERCENT = 80  # section 4, I6
UNITS = {"SYSBP": "mmHg", "DIABP": "mmHg", "PULSE": "beats/min", "TEMP": "C", "HEIGHT": "cm", "WEIGHT": "kg"}

# ---------------------------------------------------------------- forms
# Fields that identify a record within a subject.
RECORD_KEYS = {
    "DM": (), "DS": ("VISIT", "DSDECOD"), "IE": ("VISIT", "IETESTCD"), "MH": ("MHSPID",), "VS": ("VISIT", "VSTESTCD"),
    "QS": ("VISIT", "QSTESTCD"), "DA": ("VISIT", "DATESTCD", "DAREFID"), "EX": ("VISIT",), "AE": ("AESPID",),
    "CM": ("CMSPID",),
}
# One date per page, repeated on each row of the export: one wrong date gives one query.
PAGE_DATES = {"VS": "VSDAT", "QS": "QSDAT", "DA": "DADAT", "IE": "IEDAT"}
TERMS = {"AE": "AETERM", "MH": "MHTERM", "CM": "CMTRT"}
TESTS = {"VS": "VSTESTCD", "QS": "QSTESTCD", "DA": "DATESTCD"}
DOUBLE_BLIND_VISITS = ("V3", "V4", "ET")  # the EX record of V2 is the run-in
SERIOUS = ("AESDTH", "AESLIFE", "AESHOSP", "AESDISAB", "AESCONG", "AESMIE")
CONSENT, RANDOMIZED, SCREEN_FAILURE = "INFORMED CONSENT OBTAINED", "RANDOMIZED", "SCREEN FAILURE"
EARLY_TERMINATION = ("ADVERSE EVENT", "WITHDRAWAL BY SUBJECT")
END_OF_STUDY = ("COMPLETED",) + EARLY_TERMINATION

NUMBER = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?")
WHOLE_NUMBER = re.compile(r"[0-9]+")
BLANK = ("(vacío)", "(blank)")

QUERY_COLUMNS = [
    "QUERY_ID", "RULE_ID", "STUDYID", "SITEID", "SUBJID", "USUBJID", "FORM", "VISIT", "RECORD_KEY", "FIELD", "VALUE",
    "QUERIED_DATA", "SUPPORTING_DATA", "QUERY_TEXT_ES", "QUERY_TEXT_EN", "OPENED_BY", "OPENED_DATE", "STATUS",
]
SUMMARY_COLUMNS = ["RULE_ID", "RECORDS_CHECKED", "QUERIES", "SUBJECTS_WITHOUT_DAY1"]

RawRow = dict[str, str]
SubjectKey = tuple[str, str]  # SITEID, SUBJID


# ---------------------------------------------------------------- study documents
def load_dvp(path: Path = DVP) -> dict[str, dict]:
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))["rules"]
    by_id = {rule["id"]: rule for rule in rules}
    if len(by_id) != len(rules):
        raise ValueError("a rule id appears twice in the DVP")
    return by_id


@dataclass(frozen=True)
class CrfField:
    name: str
    type: str
    required: bool
    allowed: tuple[str, ...]
    partial: bool  # partial dates allowed


def load_crf(path: Path = CRF_SPEC) -> dict[str, list[CrfField]]:
    crf: dict[str, list[CrfField]] = {form: [] for form in FORMS}
    for row in read_csv(path):
        forms = [name.strip() for name in row["form"].split(";")]
        spec = CrfField(row["field"], row["type"], row["required"] == "Y",
                        tuple(v.strip() for v in row["allowed_values"].split(";") if v.strip()), "partial" in row["format"])
        for form in FORMS if forms == ["ALL"] else forms:
            crf[form].append(spec)
    return crf


def load_thresholds(section: str, path: Path = THRESHOLDS) -> list[dict[str, str]]:
    """Rows of the table in one lettered section of reference/thresholds.md."""
    text = re.search(rf"^## {section}\. .*?(?=^## |\Z)", path.read_text(encoding="utf-8"), re.M | re.S)
    if text is None:
        raise ValueError(f"no section {section} in {path}")
    table = [[cell.strip() for cell in line.strip().strip("|").split("|")]
             for line in text.group().splitlines() if line.startswith("|")]
    return [dict(zip(table[0], cells)) for cells in table[2:]]


# ---------------------------------------------------------------- raw data
def read_date(text: str) -> RawDate | None:
    try:
        return parse_raw(text)
    except ValueError:
        return None


def full_date(text: str) -> date | None:
    """The calendar date, or None when it is blank, partial or not valid."""
    parsed = read_date(text)
    return parsed.to_date() if parsed and parsed.is_complete else None


def number(text: str) -> float | None:
    return float(text) if NUMBER.fullmatch(text) else None


def record_key(form: str, row: RawRow) -> str:
    return "/".join(row[name] for name in RECORD_KEYS[form]) or f"{row['SITEID']}-{row['SUBJID']}"


@dataclass(frozen=True)
class Record:
    form: str
    number: int  # row in the CSV file, starting at 1
    row: RawRow

    def __getitem__(self, name: str) -> str:
        return self.row[name]

    @property
    def visit(self) -> str:
        return self.row.get("VISIT", "")

    @property
    def key(self) -> str:
        return record_key(self.form, self.row)


@dataclass(frozen=True)
class Point:
    """One data point behind a query. number None = records that are missing; name "*" = the whole record."""

    form: str
    number: int | None
    name: str
    key: str

    def __str__(self) -> str:
        return f"{self.form}:{self.number or ''}:{self.name}:{self.key}"

    @classmethod
    def parse(cls, text: str) -> "Point":
        form, row_number, name, key = text.split(":", 3)
        return cls(form, int(row_number) if row_number else None, name, key)


POINT_SEPARATOR = " | "


def write_points(points: list[Point]) -> str:
    return POINT_SEPARATOR.join(str(p) for p in dict.fromkeys(points))


def read_points(text: str) -> list[Point]:
    return [Point.parse(part) for part in text.split(POINT_SEPARATOR)] if text else []


def points(records: list[Record], *names: str) -> list[Point]:
    return [Point(r.form, r.number, name, r.key) for r in records for name in names]


def read_raw(folder: Path) -> dict[str, list[RawRow]]:
    return {form: read_csv(folder / f"{form}.csv") for form in FORMS}


class Study:
    """The raw study by subject, with the facts that several rules use."""

    def __init__(self, raw: dict[str, list[RawRow]]):
        self.records = {form: [Record(form, n, row) for n, row in enumerate(raw[form], start=1)] for form in FORMS}
        self._by_subject: dict[tuple[str, SubjectKey], list[Record]] = {}
        for form, records in self.records.items():
            for r in records:
                self._by_subject.setdefault((form, (r["SITEID"], r["SUBJID"])), []).append(r)
        self.subjects = sorted({subject for _, subject in self._by_subject})

    def rows(self, form: str, subject: SubjectKey) -> list[Record]:
        return self._by_subject.get((form, subject), [])

    def source_row(self, subject: SubjectKey, queried: list["Point"]) -> RawRow:
        """The raw record a query is about; for a missing record, the first record that the subject has."""
        for p in queried:
            if p.number is not None:
                return self.records[p.form][p.number - 1].row
        return next(self.rows(form, subject)[0].row for form in FORMS if self.rows(form, subject))

    def disposition(self, subject: SubjectKey, *events: str) -> list[Record]:
        return [r for r in self.rows("DS", subject) if r["DSDECOD"] in events]

    def is_randomized(self, subject: SubjectKey) -> bool:
        return bool(self.disposition(subject, RANDOMIZED))

    def event_date(self, subject: SubjectKey, event: str) -> date | None:
        dates = [full_date(r["DSSTDAT"]) for r in self.disposition(subject, event)]
        return next((d for d in dates if d), None)

    def day1(self, subject: SubjectKey) -> date | None:
        """Day 1 = the V2 date = the date of the DS RANDOMIZED record. Never derived from EX."""
        return self.event_date(subject, RANDOMIZED)

    def consent(self, subject: SubjectKey) -> date | None:
        return self.event_date(subject, CONSENT)

    def pages(self, form: str, subject: SubjectKey) -> list[list[Record]]:
        """The rows of each page: same visit and same page date."""
        groups: dict[tuple[str, str], list[Record]] = {}
        for r in self.rows(form, subject):
            groups.setdefault((r.visit, r[PAGE_DATES[form]]), []).append(r)
        return list(groups.values())


# ---------------------------------------------------------------- findings and rules
@dataclass
class Finding:
    subject: SubjectKey
    form: str
    visit: str
    key: str
    queried: list[Point]  # data points in the form and field of the rule
    supporting: list[Point]  # other data points that the query text names
    names: str
    value: str
    text: dict[str, str | tuple[str, str]]  # placeholders; a pair when Spanish and English differ


@dataclass
class Context:
    study: Study
    crf: dict[str, list[CrfField]]
    limits: dict[str, tuple[float, float]]  # reference/thresholds.md section A
    checked: int = 0
    without_day1: set[SubjectKey] = field(default_factory=set)

    def day1(self, subject: SubjectKey) -> date | None:
        day1 = self.study.day1(subject)
        if day1 is None:
            self.without_day1.add(subject)
        return day1


Check = Callable[[Context], Iterator[Finding]]
CHECKS: dict[str, Check] = {}


def check(rule_id: str) -> Callable[[Check], Check]:
    def register(function: Check) -> Check:
        if rule_id in CHECKS:
            raise ValueError(f"{rule_id} is registered twice")
        CHECKS[rule_id] = function
        return function

    return register


def finding(records: list[Record], names: tuple[str, ...], supporting: list[Point] = (), queried: list[Point] = (),
            key: str | None = None, **text) -> Finding:
    """A finding on fields of existing records. The first record gives the subject, form, visit and key."""
    first = records[0]
    shown = [n for n in first.row if n in names or names == ("*",)]
    values = dict.fromkeys(r[n] for r in records for n in shown) if names != ("*",) else {}
    return Finding((first["SITEID"], first["SUBJID"]), first.form, first.visit, first.key if key is None else key,
                   points(records, *names) + list(queried), list(supporting), "; ".join(names), "; ".join(values), text)


def page_or_records(c: Context, form: str, name: str) -> Iterator[list[Record]]:
    """Records grouped as the site sees the field: a page date once per page, any other field once per record."""
    for subject in c.study.subjects:
        if PAGE_DATES.get(form) == name:
            yield from c.study.pages(form, subject)
        else:
            yield from ([r] for r in c.study.rows(form, subject))


def page_key(records: list[Record], name: str) -> str:
    return records[0].visit if PAGE_DATES.get(records[0].form) == name else records[0].key


def crf_fields(c: Context, *types: str) -> Iterator[tuple[str, CrfField]]:
    return ((form, spec) for form in FORMS for spec in c.crf[form] if not types or spec.type in types)


# ---------------------------------------------------------------- completeness
@check("EC001")
def required_blank(c: Context) -> Iterator[Finding]:
    for form, spec in crf_fields(c):
        if not spec.required:
            continue
        for records in page_or_records(c, form, spec.name):
            c.checked += 1
            if records[0][spec.name].strip() == "":
                yield finding(records, (spec.name,), key=page_key(records, spec.name), FIELD=spec.name)


@check("EC002")
def serious_criterion_blank(c: Context) -> Iterator[Finding]:
    for r in c.study.records["AE"]:
        if r["AESER"] != "Y":
            continue
        c.checked += 1
        for name in SERIOUS:
            if r[name].strip() == "":
                yield finding([r], (name,), points([r], "AETERM", "AESER"), AETERM=r["AETERM"], FIELD=name)


@check("EC003")
def end_date_blank(c: Context) -> Iterator[Finding]:
    for form in ("AE", "MH", "CM"):
        for r in c.study.records[form]:
            ongoing = f"{form}ONGO"
            if r[ongoing] != "N":
                continue
            c.checked += 1
            if r[f"{form}ENDAT"].strip() == "":
                yield finding([r], (f"{form}ENDAT",), points([r], TERMS[form], ongoing), TERM=r[TERMS[form]],
                              ONGO_FIELD=ongoing)


@check("EC004")
def criterion_missing(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        visits: dict[str, list[Record]] = {}
        for r in c.study.rows("IE", subject):
            visits.setdefault(r.visit, []).append(r)
        for records in visits.values():
            not_met = [r for r in records if r["IEYN"] == "N"]
            if not not_met:
                continue
            c.checked += 1
            if all(r["IETESTCD"].strip() == "" for r in records):
                yield finding(not_met, ("IETESTCD",), points(not_met, "IEYN"))


@check("EC005")
def page_missing(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        day1 = c.day1(subject)
        if day1 is None:
            continue
        stops = [full_date(r["DSSTDAT"]) for r in c.study.disposition(subject, *EARLY_TERMINATION)]
        if None in stops:  # the date is blank or not valid: EC001 or EC011 reports it
            continue
        for visit, last_day in LAST_DAY.items():
            if any(stop <= date_for_study_day(day1, last_day) for stop in stops):
                continue
            for form in ("VS", "QS", "DA"):
                c.checked += 1
                if not any(r.visit == visit for r in c.study.rows(form, subject)):
                    yield Finding(subject, form, visit, visit, [Point(form, None, "*", visit)], [], "*", "",
                                  {"FORM": form, "VISIT": visit})


@check("EC006")
def disposition_missing(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        needed = [((CONSENT,), (CONSENT, CONSENT))]
        if c.study.is_randomized(subject):
            first = ", ".join(END_OF_STUDY[:-1])
            needed.append((END_OF_STUDY, (f"{first} o {END_OF_STUDY[-1]}", f"{first} or {END_OF_STUDY[-1]}")))
        for events, shown in needed:
            c.checked += 1
            if not c.study.disposition(subject, *events):
                key = "/".join(events)
                yield Finding(subject, "DS", "", key, [Point("DS", None, "*", key)], [], "DSDECOD", "",
                              {"DSDECOD_EXPECTED": shown})


# ---------------------------------------------------------------- conformance
@check("EC010")
def not_an_option(c: Context) -> Iterator[Finding]:
    for form, spec in crf_fields(c, "choice"):
        for r in c.study.records[form]:
            if r[spec.name].strip() == "":
                continue
            c.checked += 1
            if r[spec.name] not in spec.allowed:
                yield finding([r], (spec.name,), FIELD=spec.name, VALUE=r[spec.name])


@check("EC011")
def not_a_date(c: Context) -> Iterator[Finding]:
    for form, spec in crf_fields(c, "date"):
        for records in page_or_records(c, form, spec.name):
            value = records[0][spec.name]
            if value.strip() == "":
                continue
            c.checked += 1
            parsed = read_date(value)
            if parsed is None or not (parsed.is_complete or spec.partial):
                yield finding(records, (spec.name,), key=page_key(records, spec.name), FIELD=spec.name, VALUE=value)


@check("EC012")
def not_a_number(c: Context) -> Iterator[Finding]:
    for form, spec in crf_fields(c, "number"):
        pattern = WHOLE_NUMBER if spec.name == "DAORRES" else NUMBER
        for r in c.study.records[form]:
            if r[spec.name].strip() == "":
                continue
            c.checked += 1
            if not pattern.fullmatch(r[spec.name]):
                yield finding([r], (spec.name,), FIELD=spec.name, VALUE=r[spec.name])


@check("EC013")
def wrong_unit(c: Context) -> Iterator[Finding]:
    for r in c.study.records["VS"]:
        if r["VSTESTCD"] not in UNITS or r["VSORRESU"].strip() == "":
            continue
        c.checked += 1
        if r["VSORRESU"] != UNITS[r["VSTESTCD"]]:
            yield finding([r], ("VSORRESU",), points([r], "VSTESTCD"), VSTESTCD=r["VSTESTCD"], VSORRESU=r["VSORRESU"])


# ---------------------------------------------------------------- plausibility: values
@check("EC020")
def extreme_vital_sign(c: Context) -> Iterator[Finding]:
    for r in c.study.records["VS"]:
        value = number(r["VSORRES"])
        if r["VSTESTCD"] not in c.limits or value is None:
            continue
        c.checked += 1
        low, high = c.limits[r["VSTESTCD"]]
        if value < low or value > high:
            yield finding([r], ("VSORRES",), points([r], "VSTESTCD", "VSORRESU", "VISIT"), VSTESTCD=r["VSTESTCD"],
                          VSORRES=r["VSORRES"], VSORRESU=r["VSORRESU"], VISIT=r.visit)


def first_record(records: list[Record], **values: str) -> Record | None:
    return next((r for r in records if all(r[name] == value for name, value in values.items())), None)


@check("EC021")
def diastolic_above_systolic(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        records = c.study.rows("VS", subject)
        for visit in dict.fromkeys(r.visit for r in records):
            systolic = first_record(records, VISIT=visit, VSTESTCD="SYSBP")
            diastolic = first_record(records, VISIT=visit, VSTESTCD="DIABP")
            if not systolic or not diastolic:
                continue
            high, low = number(systolic["VSORRES"]), number(diastolic["VSORRES"])
            if high is None or low is None:
                continue
            c.checked += 1
            if low >= high:
                yield finding([diastolic, systolic], ("VSORRES",), points([diastolic, systolic], "VISIT"), VISIT=visit,
                              DIABP=diastolic["VSORRES"], SYSBP=systolic["VSORRES"])


@check("EC022")
def more_returned_than_dispensed(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        records = c.study.rows("DA", subject)
        for bottle in dict.fromkeys(r["DAREFID"] for r in records if r["DAREFID"].strip()):
            returned = first_record(records, DAREFID=bottle, DATESTCD="RETAMT")
            dispensed = first_record(records, DAREFID=bottle, DATESTCD="DISPAMT")
            if not returned or not dispensed:
                continue
            back, out = number(returned["DAORRES"]), number(dispensed["DAORRES"])
            if back is None or out is None:
                continue
            c.checked += 1
            if back > out:
                yield finding([returned, dispensed], ("DAORRES",), points([returned, dispensed], "DAREFID"),
                              DAREFID=bottle, RETAMT=returned["DAORRES"], DISPAMT=dispensed["DAORRES"])


# ---------------------------------------------------------------- plausibility: dates
@check("EC030")
def outside_site_period(c: Context) -> Iterator[Finding]:
    fields = [("VS", "VSDAT"), ("QS", "QSDAT"), ("DA", "DADAT"), ("EX", "EXSTDAT"), ("EX", "EXENDAT"), ("DS", "DSSTDAT"),
              ("IE", "IEDAT")]
    for form, name in fields:
        for records in page_or_records(c, form, name):
            value, site = full_date(records[0][name]), records[0]["SITEID"]
            if value is None or site not in SITE_PERIODS:
                continue
            c.checked += 1
            first, last = SITE_PERIODS[site]
            if not first <= value <= last:
                yield finding(records, (name,), key=page_key(records, name), FIELD=name, VALUE=records[0][name])


@check("EC031")
def end_before_start(c: Context) -> Iterator[Finding]:
    for form in ("AE", "MH", "CM", "EX"):
        for r in c.study.records[form]:
            start, end = full_date(r[f"{form}STDAT"]), full_date(r[f"{form}ENDAT"])
            if start is None or end is None:
                continue
            c.checked += 1
            if end < start:
                named = points([r], TERMS[form]) if form in TERMS else []
                yield finding([r], (f"{form}ENDAT",), points([r], f"{form}STDAT") + named, START=r[f"{form}STDAT"],
                              END=r[f"{form}ENDAT"], TERM=r[TERMS[form]] if form in TERMS else f"{form} {r.visit}")


def compare_with_consent(c: Context, form: str, wrong: Callable[[date, date], bool]) -> Iterator[Finding]:
    name, term = f"{form}STDAT", TERMS[form]
    for r in c.study.records[form]:
        subject = (r["SITEID"], r["SUBJID"])
        start, consent = full_date(r[name]), c.study.consent(subject)
        if start is None or consent is None:
            continue
        c.checked += 1
        if wrong(start, consent):
            signed = c.study.disposition(subject, CONSENT)
            yield finding([r], (name,), points([r], term) + points(signed, "DSSTDAT"),
                          **{term: r[term], name: r[name], "ICDAT": signed[0]["DSSTDAT"]})


@check("EC032")
def event_before_consent(c: Context) -> Iterator[Finding]:
    return compare_with_consent(c, "AE", lambda start, consent: start < consent)


@check("EC033")
def history_after_consent(c: Context) -> Iterator[Finding]:
    return compare_with_consent(c, "MH", lambda start, consent: start > consent)


@check("EC034")
def outside_visit_window(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        day1 = c.day1(subject)
        if day1 is None:
            continue
        for form, name in PAGE_DATES.items():
            for records in c.study.pages(form, subject):
                visit, value = records[0].visit, full_date(records[0][name])
                if visit not in VISIT_WINDOWS or value is None:
                    continue
                c.checked += 1
                first, last = VISIT_WINDOWS[visit]
                day = study_day(value, day1)
                if not first <= day <= last:
                    yield finding(records, (name,), points(records, "VISIT"), key=visit, VISIT=visit,
                                  VALUE=records[0][name], STUDY_DAY=str(day))


@check("EC035")
def screening_before_consent(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        consent = c.study.consent(subject)
        if consent is None:
            continue
        for form, name in PAGE_DATES.items():
            for records in c.study.pages(form, subject):
                value = full_date(records[0][name])
                if records[0].visit != "V1" or value is None:
                    continue
                c.checked += 1
                if value < consent:
                    signed = c.study.disposition(subject, CONSENT)
                    yield finding(records, (name,), points(signed, "DSSTDAT") + points(records, "VISIT"), key="V1",
                                  FORM=form, VALUE=records[0][name], ICDAT=signed[0]["DSSTDAT"])


@check("EC036")
def treatment_interval(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        day1 = c.day1(subject)
        records = [r for r in c.study.rows("EX", subject) if full_date(r["EXSTDAT"])]
        records.sort(key=lambda r: full_date(r["EXSTDAT"]))
        c.checked += len(records)
        wrong: dict[int, tuple[Record, list[Record]]] = {}  # record number: the record and those it overlaps
        double_blind = [r for r in records if r.visit in DOUBLE_BLIND_VISITS]
        if day1 and double_blind and full_date(double_blind[0]["EXSTDAT"]) != day1:
            wrong[double_blind[0].number] = (double_blind[0], [])
        closed = [r for r in records if full_date(r["EXENDAT"]) and full_date(r["EXENDAT"]) >= full_date(r["EXSTDAT"])]
        for earlier, later in combinations(closed, 2):
            if full_date(later["EXSTDAT"]) <= full_date(earlier["EXENDAT"]):
                wrong.setdefault(later.number, (later, []))[1].append(earlier)
        randomized = c.study.disposition(subject, RANDOMIZED)
        for r, others in wrong.values():
            yield finding([r], ("EXSTDAT",), points(randomized, "DSSTDAT") + points(others, "EXSTDAT", "EXENDAT"),
                          EXSTDAT=r["EXSTDAT"], V2DAT=randomized[0]["DSSTDAT"] if randomized else "")


# ---------------------------------------------------------------- eligibility
@check("EC040")
def age_out_of_criteria(c: Context) -> Iterator[Finding]:
    for r in c.study.records["DM"]:
        subject = (r["SITEID"], r["SUBJID"])
        birth, consent = full_date(r["BRTHDAT"]), c.study.consent(subject)
        if birth is None or consent is None or not c.study.is_randomized(subject):
            continue
        c.checked += 1
        age = age_at(birth, consent) if birth <= consent else None
        if age is None or not AGE_RANGE[0] <= age <= AGE_RANGE[1]:
            yield finding([r], ("BRTHDAT",), BRTHDAT=r["BRTHDAT"],
                          AGE=("no calculable", "not calculable") if age is None else str(age))


@check("EC041")
def symptoms_out_of_criteria(c: Context) -> Iterator[Finding]:
    for subject in filter(c.study.is_randomized, c.study.subjects):
        for visit in ("V1", "V2"):
            records = [r for r in c.study.rows("QS", subject) if r.visit == visit]
            if not records:
                continue
            c.checked += 1
            # A blank or invalid score is reported by EC001 or EC010; here it counts as possibly high.
            possible = sum(r["QSORRES"] not in ("0", "1") for r in records)
            if possible < TNSS_ITEMS_NEEDED:
                scores = ", ".join(f"{r['QSTESTCD']} = {r['QSORRES']}" for r in records)
                yield finding(records, ("QSORRES",), points(records, "QSTESTCD", "VISIT"), key=visit, VISIT=visit,
                              SCORES=scores)


@check("EC042")
def low_run_in_compliance(c: Context) -> Iterator[Finding]:
    for subject in filter(c.study.is_randomized, c.study.subjects):
        records = c.study.rows("DA", subject)
        dispensed = first_record(records, VISIT="V1", DATESTCD="DISPAMT")
        returned = first_record(records, VISIT="V2", DATESTCD="RETAMT")
        if not dispensed or not returned:
            continue
        out, back = number(dispensed["DAORRES"]), number(returned["DAORRES"])
        first, last = full_date(dispensed["DADAT"]), full_date(returned["DADAT"])
        if out is None or back is None or first is None or last is None or last <= first:
            continue
        c.checked += 1
        days = (last - first).days  # from V1 to the day before V2
        if 100 * (out - back) < MIN_COMPLIANCE_PERCENT * days:
            tenths = 1000 * (out - back) // days  # rounded down, so it never shows the limit itself
            yield finding([returned, dispensed], ("DAORRES",), COMPLIANCE=f"{tenths / 10:.1f}",
                          DISPAMT=dispensed["DAORRES"], RETAMT=returned["DAORRES"])


@check("EC043")
def eligibility_and_disposition(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        assessed = c.study.rows("IE", subject)
        if not assessed:
            continue
        c.checked += 1
        not_met = [r for r in assessed if r["IEYN"] == "N"]
        randomized = c.study.disposition(subject, RANDOMIZED)
        failed = c.study.disposition(subject, SCREEN_FAILURE)
        if randomized and not_met:
            yield finding(not_met, ("IEYN",), queried=points(randomized, "DSDECOD"), IEYN="N", DSDECOD=RANDOMIZED)
        if failed and all(r["IEYN"] == "Y" for r in assessed):
            yield finding(assessed, ("IEYN",), queried=points(failed, "DSDECOD"), IEYN="Y", DSDECOD=SCREEN_FAILURE)


@check("EC044")
def data_after_screen_failure(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        failed = c.study.disposition(subject, SCREEN_FAILURE)
        if not failed:
            continue
        c.checked += 1
        for form in ("DS", "EX", "VS", "QS", "DA"):
            for visit in DOUBLE_BLIND_VISITS if form == "EX" else ("V3", "V4"):
                records = [r for r in c.study.rows(form, subject) if r.visit == visit]
                if records:
                    yield finding(records, ("*",), points(failed, "DSDECOD"), key=visit, FORM=form, VISIT=visit)


# ---------------------------------------------------------------- adverse events and disposition
@check("EC050")
def seriousness(c: Context) -> Iterator[Finding]:
    for r in c.study.records["AE"]:
        c.checked += 1
        criteria = [r[name] for name in SERIOUS]
        if (r["AESER"] == "Y" and all(v == "N" for v in criteria)) or (r["AESER"] == "N" and "Y" in criteria):
            yield finding([r], ("AESER",), points([r], "AETERM", *SERIOUS), AETERM=r["AETERM"], AESER=r["AESER"])


@check("EC051")
def fatal_outcome(c: Context) -> Iterator[Finding]:
    for r in c.study.records["AE"]:
        if r["AEOUT"].strip() == "":
            continue
        c.checked += 1
        if (r["AEOUT"] == "FATAL") != (r["AESDTH"] == "Y"):
            yield finding([r], ("AEOUT", "AESDTH"), points([r], "AETERM"), AETERM=r["AETERM"], AEOUT=r["AEOUT"],
                          AESDTH=r["AESDTH"])


@check("EC052")
def ongoing_event(c: Context) -> Iterator[Finding]:
    for r in c.study.records["AE"]:
        if r["AEONGO"] != "Y":
            continue
        c.checked += 1
        if r["AEENDAT"].strip() or r["AEOUT"] in ("RECOVERED/RESOLVED", "RECOVERED/RESOLVED WITH SEQUELAE"):
            yield finding([r], ("AEONGO", "AEOUT", "AEENDAT"), points([r], "AETERM"), AETERM=r["AETERM"],
                          AEOUT=r["AEOUT"], AEENDAT=r["AEENDAT"])


@check("EC053")
def withdrawal_for_event(c: Context) -> Iterator[Finding]:
    for subject in c.study.subjects:
        c.checked += 1
        events = c.study.rows("AE", subject)
        withdrawn = [r for r in events if r["AEACN"] == "DRUG WITHDRAWN"]
        stopped = c.study.disposition(subject, "ADVERSE EVENT")
        if withdrawn and not stopped:
            ended = c.study.disposition(subject, *END_OF_STUDY)
            yield finding(withdrawn, ("AEACN",), queried=points(ended, "DSDECOD"),
                          DSDECOD="; ".join(r["DSDECOD"] for r in ended))
        if stopped and not withdrawn:
            yield finding(stopped, ("DSDECOD",), queried=points(events, "AEACN"), DSDECOD="ADVERSE EVENT")


# ---------------------------------------------------------------- schedule and duplicates
@check("EC060")
def height_weight_visit(c: Context) -> Iterator[Finding]:
    for r in c.study.records["VS"]:
        if r["VSTESTCD"] not in ("HEIGHT", "WEIGHT"):
            continue
        c.checked += 1
        if r.visit != "V1":
            yield finding([r], ("VSTESTCD",), points([r], "VISIT"), VSTESTCD=r["VSTESTCD"], VISIT=r.visit)


def repeated(records: list[Record], identity: Callable[[Record], tuple[str, ...]]) -> Iterator[list[Record]]:
    """Groups of two or more records with the same identity; a blank part is reported by EC001 and skipped here."""
    groups: dict[tuple[str, ...], list[Record]] = {}
    for r in records:
        if all(part.strip() for part in identity(r)):
            groups.setdefault(identity(r), []).append(r)
    return (group for group in groups.values() if len(group) > 1)


@check("EC061")
def repeated_subject(c: Context) -> Iterator[Finding]:
    c.checked += len(c.study.records["DM"])
    for group in repeated(c.study.records["DM"], lambda r: (r["SITEID"], r["SUBJID"])):
        yield finding(group, ("SUBJID",), points(group, "SITEID"), SITEID=group[0]["SITEID"], SUBJID=group[0]["SUBJID"])


@check("EC062")
def repeated_test(c: Context) -> Iterator[Finding]:
    for form, test in TESTS.items():
        extra = ("DAREFID",) if form == "DA" else ()
        c.checked += len(c.study.records[form])
        identity = ("SITEID", "SUBJID", "VISIT", test, *extra)
        for group in repeated(c.study.records[form], lambda r: tuple(r[name] for name in identity)):
            yield finding(group, ("*",), TESTCD=group[0][test], VISIT=group[0].visit)


@check("EC063")
def repeated_event(c: Context) -> Iterator[Finding]:
    c.checked += len(c.study.records["AE"])

    def identity(r: Record) -> tuple[str, ...]:
        return r["SITEID"], r["SUBJID"], "".join(r["AETERM"].split()).casefold(), r["AESTDAT"]

    for group in repeated(c.study.records["AE"], identity):
        yield finding(group, ("AETERM", "AESTDAT"), AETERM=group[0]["AETERM"], AESTDAT=group[0]["AESTDAT"])


# ---------------------------------------------------------------- run
def fill(template: str, text: dict[str, str | tuple[str, str]], language: int) -> str:
    """Fill the placeholders; one that the check does not give is an error."""
    values = {name: value if isinstance(value, str) else value[language] for name, value in text.items()}
    return template.format_map({name: value if value.strip() else BLANK[language] for name, value in values.items()})


def run_checks(raw: dict[str, list[RawRow]], dvp: dict[str, dict] | None = None) -> tuple[list[RawRow], list[RawRow]]:
    """Return the open queries and one summary row per rule, in the order of the DVP."""
    dvp = dvp or load_dvp()
    rules = {rule_id: rule for rule_id, rule in dvp.items() if rule["action"] == "query"}
    if set(rules) != set(CHECKS):
        raise ValueError(f"rules and checks do not match: {sorted(set(rules) ^ set(CHECKS))}")
    study, crf = Study(raw), load_crf()
    limits = {t["VSTESTCD"]: (float(t["Low limit"]), float(t["High limit"])) for t in load_thresholds("A")}
    queries, summary = [], []
    for rule_id, rule in rules.items():
        context = Context(study, crf, limits)
        found = sorted(CHECKS[rule_id](context), key=lambda f: f.subject)
        for f in found:
            site, subjid = f.subject
            row = study.source_row(f.subject, f.queried)
            queries.append({
                "QUERY_ID": f"Q{len(queries) + 1:05d}", "RULE_ID": rule_id, "STUDYID": row["STUDYID"], "SITEID": site,
                "SUBJID": subjid, "USUBJID": usubjid(row), "FORM": f.form, "VISIT": f.visit,
                "RECORD_KEY": f.key, "FIELD": f.names, "VALUE": f.value, "QUERIED_DATA": write_points(f.queried),
                "SUPPORTING_DATA": write_points(f.supporting), "QUERY_TEXT_ES": fill(rule["query_text_es"], f.text, 0),
                "QUERY_TEXT_EN": fill(rule["query_text_en"], f.text, 1), "OPENED_BY": sim.QUERY_OPENED_BY,
                "OPENED_DATE": sim.QUERY_OPENED_DATE, "STATUS": "OPEN",
            })
        summary.append({"RULE_ID": rule_id, "RECORDS_CHECKED": str(context.checked), "QUERIES": str(len(found)),
                        "SUBJECTS_WITHOUT_DAY1": str(len(context.without_day1))})
    return queries, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the edit checks on a raw study folder and open queries.")
    parser.add_argument("--raw", type=Path, default=Path("data/raw/clean"))
    parser.add_argument("--out", type=Path, default=Path("output/queries/clean"))
    args = parser.parse_args()
    queries, summary = run_checks(read_raw(args.raw))
    write_csv(args.out / "queries_open.csv", QUERY_COLUMNS, queries)
    write_csv(args.out / "rule_summary.csv", SUMMARY_COLUMNS, summary)
    print(f"{len(queries)} queries opened by {len(summary)} rules")


if __name__ == "__main__":
    main()
