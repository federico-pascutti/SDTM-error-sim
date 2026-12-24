"""Shared mapping rules: raw input, USUBJID, ISO dates, visits, EPOCH, study day, sequence numbers.

Raw CSVs are read as text. Char values are str ("" = null); Num values are int, float or None.
"""

import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sdtm_error_sim.dates import parse_raw, study_day

STUDYID = "FICT-RHI-201"
FORMS = ("DM", "DS", "IE", "MH", "VS", "QS", "DA", "EX", "AE", "CM")
VISITNUM = {"V1": 1, "V2": 2, "V3": 3, "V4": 4, "ET": 90}
VISIT = {"V1": "SCREENING", "V2": "BASELINE", "V3": "WEEK 2", "V4": "WEEK 4", "ET": "EARLY TERMINATION"}
# Raw date fields of each form, for the latest date of participation (RFPENDTC).
DATE_FIELDS = {
    "DM": (), "DS": ("DSSTDAT",), "IE": ("IEDAT",), "MH": (), "VS": ("VSDAT",), "QS": ("QSDAT",),
    "DA": ("DADAT",), "EX": ("EXSTDAT", "EXENDAT"), "AE": ("AESTDAT", "AEENDAT"), "CM": ("CMSTDAT", "CMENDAT"),
}
VISIT_FORMS = ("IE", "VS", "QS", "DA", "DS")
Row = dict[str, object]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def usubjid(row: dict[str, str]) -> str:
    return f"{row['STUDYID']}-{row['SITEID']}-{row['SUBJID']}"


def iso(raw: str) -> str:
    """Raw DD-MMM-YYYY (partial allowed) -> ISO 8601 with only the known parts; "" stays ""."""
    if raw == "":
        return ""
    d = parse_raw(raw)
    if d.month is None:
        return f"{d.year:04d}"
    if d.day is None:
        return f"{d.year:04d}-{d.month:02d}"
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"


def complete(iso_text: str) -> date | None:
    """The calendar date of a complete ISO date; None for null or partial."""
    return date.fromisoformat(iso_text) if len(iso_text) == 10 else None


@dataclass
class Subject:
    usubjid: str
    siteid: str
    subjid: str
    arm: str = ""  # from the randomization list; "" for screen failures
    rficdtc: str = ""
    rfstdtc: str = ""
    rfendtc: str = ""
    rfxstdtc: str = ""
    rfxendtc: str = ""
    rfpendtc: str = ""
    last_visit: str = ""  # date of V4 or ET
    screen_failure: str = ""  # DS date of SCREEN FAILURE
    run_in_start: str = ""  # EXSTDTC of the run-in record


@dataclass
class Study:
    raw: dict[str, list[dict[str, str]]]
    randomization: list[dict[str, str]]
    subjects: dict[str, Subject] = field(default_factory=dict)


def load(raw_dir: Path, randomization_csv: Path) -> Study:
    study = Study({form: read_csv(raw_dir / f"{form}.csv") for form in FORMS}, read_csv(randomization_csv))
    arms = {(r["SITEID"], r["SUBJID"]): r["ARM"] for r in study.randomization if r["SUBJID"]}
    for row in study.raw["DM"]:
        study.subjects[usubjid(row)] = Subject(usubjid(row), row["SITEID"], row["SUBJID"],
                                               arm=arms.get((row["SITEID"], row["SUBJID"]), ""))
    for row in study.raw["DS"]:
        s = study.subjects[usubjid(row)]
        if row["DSDECOD"] == "INFORMED CONSENT OBTAINED":
            s.rficdtc = iso(row["DSSTDAT"])
        if row["DSDECOD"] == "SCREEN FAILURE":
            s.screen_failure = iso(row["DSSTDAT"])
    ex_by_subject: dict[str, list[tuple[str, str]]] = {}
    for row in study.raw["EX"]:
        ex_by_subject.setdefault(usubjid(row), []).append((iso(row["EXSTDAT"]), iso(row["EXENDAT"])))
    for key, intervals in ex_by_subject.items():
        s = study.subjects[key]
        intervals.sort()
        s.run_in_start = intervals[0][0]
        s.rfxstdtc = intervals[0][0]
        s.rfxendtc = max(end for _, end in intervals)
        double_blind = intervals[1:]
        if double_blind and s.arm:
            s.rfstdtc = double_blind[0][0]
            s.rfendtc = max(end for _, end in double_blind)
    for form in VISIT_FORMS:
        date_field = DATE_FIELDS[form][0]
        for row in study.raw[form]:
            if row["VISIT"] in ("V4", "ET"):
                s = study.subjects[usubjid(row)]
                s.last_visit = max(s.last_visit, iso(row[date_field]))
    for form, fields in DATE_FIELDS.items():
        for row in study.raw[form]:
            s = study.subjects[usubjid(row)]
            for name in fields:
                value = iso(row[name])
                if complete(value):
                    s.rfpendtc = max(s.rfpendtc, value)
    for s in study.subjects.values():
        if s.screen_failure:
            s.rfpendtc = s.screen_failure
    return study


def study_day_of(iso_text: str, subject: Subject) -> int | None:
    d, day1 = complete(iso_text), complete(subject.rfstdtc)
    return study_day(d, day1) if d and day1 else None


def epoch_by_visit(visit: str, subject: Subject) -> str:
    if visit == "V1":
        return "SCREENING"
    return "TREATMENT" if subject.rfstdtc else "RUN-IN"


def epoch_by_date(iso_text: str, subject: Subject) -> str:
    """On or before V1 (consent) = SCREENING; before RFSTDTC = RUN-IN; from RFSTDTC = TREATMENT; partial = null."""
    d = complete(iso_text)
    if d is None:
        return ""
    if d <= complete(subject.rficdtc):
        return "SCREENING"
    day1 = complete(subject.rfstdtc)
    return "TREATMENT" if day1 and d >= day1 else "RUN-IN"


def add_seq(rows: list[Row], domain: str, sort_key) -> list[Row]:
    """Sort by USUBJID then sort_key, and number --SEQ 1..n within USUBJID."""
    rows.sort(key=lambda r: (r["USUBJID"], sort_key(r)))
    last, n = None, 0
    for r in rows:
        n = n + 1 if r["USUBJID"] == last else 1
        last = r["USUBJID"]
        r[f"{domain}SEQ"] = n
    return rows


def flag_last_before_exposure(rows: list[Row], domain: str, subjects: dict[str, Subject]) -> None:
    """--LOBXFL = Y on the latest record on or before RFXSTDTC with a result, per USUBJID and --TESTCD."""
    best: dict[tuple, Row] = {}
    for r in rows:
        r[f"{domain}LOBXFL"] = ""
        ref = complete(subjects[r["USUBJID"]].rfxstdtc)
        d = complete(r[f"{domain}DTC"])
        if ref is None or d is None or d > ref or r[f"{domain}STRESC"] == "":
            continue
        key = (r["USUBJID"], r[f"{domain}TESTCD"])
        if key not in best or (d, r[f"{domain}SEQ"]) > (complete(best[key][f"{domain}DTC"]), best[key][f"{domain}SEQ"]):
            best[key] = r
    for r in best.values():
        r[f"{domain}LOBXFL"] = "Y"


def number(text: str) -> int | float | None:
    if text == "":
        return None
    value = float(text)
    return int(value) if value.is_integer() and "." not in text else value


def spid_order(r: Row, domain: str) -> int:
    return int(r[f"{domain}SPID"])
