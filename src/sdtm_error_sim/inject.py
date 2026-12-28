"""Inject the seeded defects of defects/catalog.yaml and write the injection log.

python -m sdtm_error_sim.inject --stage raw    site errors: data/raw/clean -> data/raw/seeded
python -m sdtm_error_sim.inject --stage sdtm   programming errors: edits the SDTM datasets in output/seeded

The catalog describes targets and changes in words, so each defect is one function registered under its ID. Site and subject
type come from the catalog. How the words are read is recorded in docs/scoring_readings.md.
"""

import argparse
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import yaml

from sdtm_error_sim.dates import date_for_study_day, format_raw, study_day
from sdtm_error_sim.edit_checks import RANDOMIZED, Record, Study, SubjectKey, full_date, read_raw, record_key
from sdtm_error_sim.generate_raw import read_columns, write_csv
from sdtm_error_sim.sdtm import spec
from sdtm_error_sim.sdtm.ae import code, load_dictionary
from sdtm_error_sim.sdtm.common import STUDYID, Row, Subject, add_seq, epoch_by_date, load, read_csv, spid_order, study_day_of
from sdtm_error_sim.sdtm.dm import ARMCD
from sdtm_error_sim.sdtm.write import write_domain

CATALOG = Path(__file__).resolve().parents[2] / "defects" / "catalog.yaml"
FIRST = ("D27",)  # resolved before the rest of the catalog (study/amendments.md, 2026-12-28)
COMPLETED = "COMPLETED"
SUBJECT_TYPES = {
    "randomized_completer": COMPLETED, "discontinued_ae": "ADVERSE EVENT", "discontinued_withdrawal": "WITHDRAWAL BY SUBJECT",
}
SITES = ("101", "102", "103")
LOG_COLUMNS = ["DEFECT_ID", "STAGE", "USUBJID", "DOMAIN", "VARIABLE", "RECORD_KEY", "ACTION", "ORIGINAL_VALUE", "SEEDED_VALUE",
               "ROLE", "RELATED_USUBJID"]
# Variables that identify an SDTM record within a subject, without --SEQ or row numbers.
SDTM_KEYS = {
    "DM": (), "AE": ("AESPID",), "CM": ("CMSPID",), "MH": ("MHSPID",), "VS": ("VISIT", "VSTESTCD"), "QS": ("VISIT", "QSTESTCD"),
    "DA": ("VISIT", "DATESTCD"), "IE": ("VISIT", "IETESTCD"), "EX": ("EXSTDTC", "EXTRT"), "DS": ("DSCAT", "DSDECOD"),
    "TS": ("TSPARMCD", "TSSEQ"),
}


class InjectionError(ValueError):
    """A target that cannot be resolved, or a change that cannot be made. It is never skipped."""


def load_catalog(path: Path = CATALOG) -> dict[str, dict]:
    return {entry["id"]: entry for entry in yaml.safe_load(path.read_text(encoding="utf-8"))["defects"]}


def catalog_variables(entry: dict) -> tuple[str, ...]:
    return tuple(name.strip() for name in entry["variable"].split(","))


def sdtm_key(domain: str, row: Row) -> str:
    return "/".join(str(row[name]) for name in SDTM_KEYS[domain])


# ---------------------------------------------------------------- targets
def ongoing_history(study: Study, subject: SubjectKey) -> list[Record]:
    return [r for r in study.rows("MH", subject) if r["MHONGO"] == "Y" and full_date(r["MHSTDAT"])]


def late_events(study: Study, subject: SubjectKey) -> list[Record]:
    day1 = study.day1(subject)
    return [r for r in study.rows("AE", subject)
            if full_date(r["AESTDAT"]) and study_day(full_date(r["AESTDAT"]), day1) >= 11]


def events(condition: Callable[[Record], bool] = lambda r: True) -> Callable[[Study, SubjectKey], list[Record]]:
    return lambda study, subject: [r for r in study.rows("AE", subject) if condition(r)]


# The "needs" of the catalog: the raw records that make a subject eligible. The first one is the target record.
NEEDS: dict[str, Callable[[Study, SubjectKey], list[Record]]] = {
    "D02": events(lambda r: r["AEONGO"] == "N"),
    "D03": events(),
    "D05": ongoing_history,
    "D09": events(lambda r: r["AESEV"] == "MILD"),
    "D10": events(),
    "D11": events(),
    "D12": lambda study, subject: study.rows("AE", subject)[1:],
    "D16": events(lambda r: r["AESER"] == "N"),
    "D17": events(lambda r: r["AETERM"] == "cefalea"),
    "D21": late_events,
    "D27": events(lambda r: not full_date(r["AESTDAT"])),
}


@dataclass(frozen=True)
class Target:
    subject: SubjectKey
    record: Record | None = None  # the record that the "needs" of the catalog points to
    source: SubjectKey | None = None  # D22: the subject whose demographics are copied


def resolve(study: Study, catalog: dict[str, dict]) -> dict[str, Target]:
    """The subject of each defect: the first that matches, by SUBJID, and is not used by another defect."""
    of_type = {name: [s for s in study.subjects if study.is_randomized(s) and study.disposition(s, event)]
               for name, event in SUBJECT_TYPES.items()}
    targets: dict[str, Target] = {}
    used: set[SubjectKey] = set()
    for defect_id in sorted(catalog, key=lambda d: d not in FIRST):  # a stable sort: the rest stay in catalog order
        wanted = catalog[defect_id]["target"]
        sites = SITES if wanted["site"] == "any" else (wanted["site"],)
        candidates = [s for site in sites for s in of_type[wanted["subject_type"]] if s[0] == site]
        for subject in candidates:
            records = NEEDS[defect_id](study, subject) if defect_id in NEEDS else [None]
            source = None
            if defect_id == "D22":
                later = [s for s in candidates if s > subject]
                if not later:
                    continue
                source = later[0]
            if subject not in used and records:
                targets[defect_id] = Target(subject, records[0], source)
                used |= {subject, source} - {None}
                break
        else:
            raise InjectionError(f"{defect_id}: no subject matches the target {wanted}")
    return {defect_id: targets[defect_id] for defect_id in catalog}


# ---------------------------------------------------------------- log
@dataclass
class Log:
    catalog: dict[str, dict]
    rows: list[dict[str, str]] = field(default_factory=list)

    def add(self, defect_id: str, usubjid: str, variable: str, key: str, action: str, old, new, related: str = "") -> None:
        entry = self.catalog[defect_id]
        self.rows.append({
            "DEFECT_ID": defect_id, "STAGE": entry["stage"], "USUBJID": usubjid, "DOMAIN": entry["domain"], "VARIABLE": variable,
            "RECORD_KEY": key, "ACTION": action, "ORIGINAL_VALUE": "" if old is None else str(old),
            "SEEDED_VALUE": "" if new is None else str(new),
            "ROLE": "seeded" if variable in catalog_variables(entry) else "derived", "RELATED_USUBJID": related,
        })

    def check_effect(self, defect_id: str) -> None:
        if not any(r["DEFECT_ID"] == defect_id and r["ROLE"] == "seeded" for r in self.rows):
            raise InjectionError(f"{defect_id}: the change leaves the data as they were")


# ---------------------------------------------------------------- raw stage
@dataclass
class RawEdit:
    """One raw defect being injected: its target and the tools to change, add or delete records."""

    defect_id: str
    target: Target
    study: Study  # the clean data, for reading
    raw: dict[str, list[dict[str, str]]]  # the data that change; same row order as study until rows are added
    randomization: list[dict[str, str]]
    log: Log

    @property
    def usubjid(self) -> str:
        return "-".join((STUDYID, *self.target.subject))

    @property
    def form(self) -> str:
        return self.log.catalog[self.defect_id]["domain"]

    def rows(self, **values: str) -> list[dict[str, str]]:
        found = [r for r in self.raw[self.form] if (r["SITEID"], r["SUBJID"]) == self.target.subject
                 and all(r[name] == value for name, value in values.items())]
        if not found:
            raise InjectionError(f"{self.defect_id}: {self.usubjid} has no {self.form} record with {values}")
        return found

    def change(self, row: dict[str, str], related: str = "", **values: str) -> None:
        key = record_key(self.form, row)
        for name, value in values.items():
            if row[name] != value:
                self.log.add(self.defect_id, self.usubjid, name, key, "MODIFY", row[name], value, related)
                row[name] = value

    def whole_record(self, action: str, row: dict[str, str]) -> None:
        for name in catalog_variables(self.log.catalog[self.defect_id]):
            old, new = ("", row[name]) if action == "INSERT" else (row[name], "")
            self.log.add(self.defect_id, self.usubjid, name, record_key(self.form, row), action, old, new)

    def insert(self, **values: str) -> None:
        """Add a record on a log form, after the last record of the subject."""
        rows, number = self.raw[self.form], f"{self.form}SPID"
        mine = [int(r[number]) for r in rows if (r["SITEID"], r["SUBJID"]) == self.target.subject]
        row = dict.fromkeys(read_columns()[self.form], "")
        row.update(STUDYID=STUDYID, SITEID=self.target.subject[0], SUBJID=self.target.subject[1])
        row[number] = str(max(mine, default=0) + 1)
        row.update(values)
        rows.insert(sum((r["SITEID"], r["SUBJID"]) <= self.target.subject for r in rows), row)
        self.whole_record("INSERT", row)


RawChange = Callable[[RawEdit], None]
RAW: dict[str, RawChange] = {}


def raw_defect(defect_id: str) -> Callable[[RawChange], RawChange]:
    def register(function: RawChange) -> RawChange:
        RAW[defect_id] = function
        return function

    return register


def target_row(e: RawEdit) -> dict[str, str]:
    """The row to change for a defect whose target is one record of a log form."""
    return e.rows(**{f"{e.form}SPID": e.target.record[f"{e.form}SPID"]})[0]


def start_of(e: RawEdit, row: dict[str, str], name: str):
    day = full_date(row[name])
    if day is None:
        raise InjectionError(f"{e.defect_id}: {name} = {row[name]!r} is not a complete date")
    return day


@raw_defect("D01")
def extra_zero(e: RawEdit) -> None:
    row = e.rows(VISIT="V3", VSTESTCD="SYSBP")[0]
    e.change(row, VSORRES=str(Decimal(row["VSORRES"]) * 10))


@raw_defect("D02")
def end_before_start(e: RawEdit) -> None:
    row = target_row(e)
    e.change(row, AEENDAT=format_raw(start_of(e, row, "AESTDAT") - timedelta(days=5)))


@raw_defect("D03")
def no_severity(e: RawEdit) -> None:
    e.change(target_row(e), AESEV="")


@raw_defect("D04")
def visit_outside_window(e: RawEdit) -> None:
    for row in e.rows(VISIT="V3"):
        e.change(row, VSDAT=format_raw(date_for_study_day(e.study.day1(e.target.subject), 25)))


@raw_defect("D05")
def history_as_event(e: RawEdit) -> None:
    condition = e.target.record
    e.insert(AETERM=condition["MHTERM"], AESTDAT=condition["MHSTDAT"], AEONGO="Y", AESEV="MILD", AESER="N", AEREL="NOT RELATED",
             AEACN="NOT APPLICABLE", AEOUT="NOT RECOVERED/NOT RESOLVED")


@raw_defect("D06")
def misplaced_decimal(e: RawEdit) -> None:
    row = e.rows(VISIT="V1", VSTESTCD="WEIGHT")[0]
    e.change(row, VSORRES=str(Decimal(row["VSORRES"]) / 10))


@raw_defect("D07")
def measured_twice(e: RawEdit) -> None:
    row = e.rows(VISIT="V4", VSTESTCD="PULSE")[0]
    copy = row | {"VSORRES": str(Decimal(row["VSORRES"]) + 4)}
    position = next(i for i, r in enumerate(e.raw["VS"]) if r is row)
    e.raw["VS"].insert(position + 1, copy)
    e.whole_record("INSERT", copy)


@raw_defect("D08")
def dose_after_stop(e: RawEdit) -> None:
    last = max(e.rows(), key=lambda r: start_of(e, r, "EXSTDAT"))
    e.change(last, EXENDAT=format_raw(e.study.event_date(e.target.subject, "ADVERSE EVENT") + timedelta(days=5)))


@raw_defect("D19")
def prohibited_medication(e: RawEdit) -> None:
    day1 = e.study.day1(e.target.subject)
    e.insert(CMTRT="prednisona", CMINDC="dermatitis", CMDSTXT="20", CMDOSU="mg", CMDOSFRQ="QD", CMROUTE="ORAL",
             CMSTDAT=format_raw(date_for_study_day(day1, 8)), CMONGO="N", CMENDAT=format_raw(date_for_study_day(day1, 12)))


@raw_defect("D20")
def swapped_digits(e: RawEdit) -> None:
    row = e.rows(VISIT="V2", VSTESTCD="DIABP")[0]
    systolic = Decimal(e.rows(VISIT="V2", VSTESTCD="SYSBP")[0]["VSORRES"])
    swapped = row["VSORRES"][::-1]
    if len(swapped) != 2 or swapped[0] == "0" or Decimal(swapped) >= systolic:
        raise InjectionError(f"D20: {row['VSORRES']} cannot be swapped and stay below SYSBP {systolic}")
    e.change(row, VSORRES=swapped)


@raw_defect("D21")
def wrong_day(e: RawEdit) -> None:
    row = target_row(e)
    e.change(row, AESTDAT=format_raw(start_of(e, row, "AESTDAT") - timedelta(days=10)))


@raw_defect("D22")
def same_person_twice(e: RawEdit) -> None:
    source = e.study.rows("DM", e.target.source)[0]
    e.change(e.rows()[0], related="-".join((STUDYID, *e.target.source)),
             **{name: source[name] for name in ("BRTHDAT", "SEX", "RACE", "ETHNIC")})


@raw_defect("D23")
def low_baseline_symptoms(e: RawEdit) -> None:
    high = [r for r in e.rows(VISIT="V2") if r["QSORRES"] in ("2", "3")]
    for row in reversed(high[2:]):
        e.change(row, QSORRES="1")


@raw_defect("D25")
def bottle_of_other_arm(e: RawEdit) -> None:
    site, subjid = e.target.subject
    arm = next(r["ARM"] for r in e.randomization if (r["SITEID"], r["SUBJID"]) == (site, subjid))
    spare = [r for r in e.randomization if r["SITEID"] == site and r["SUBJID"] == "" and r["ARM"] != arm]
    if not spare:
        raise InjectionError(f"D25: no unused bottle of the other arm at site {site}")
    e.change(e.rows(VISIT="V3", DATESTCD="DISPAMT")[0], DAREFID=min(spare, key=lambda r: r["RANDNO"])["BOTTLE_V3"])


@raw_defect("D26")
def missing_page(e: RawEdit) -> None:
    for row in e.rows(VISIT="V3"):
        e.whole_record("DELETE", row)
        e.raw["QS"] = [r for r in e.raw["QS"] if r is not row]


@raw_defect("D29")
def fahrenheit(e: RawEdit) -> None:
    row = e.rows(VISIT="V4", VSTESTCD="TEMP")[0]
    e.change(row, VSORRES=str((Decimal(row["VSORRES"]) * 9 / 5 + 32).quantize(Decimal("0.1"))))


def inject_raw(raw: dict[str, list[dict[str, str]]], randomization: list[dict[str, str]],
               catalog: dict[str, dict]) -> tuple[dict[str, list[dict[str, str]]], list[dict[str, str]]]:
    """Return the seeded raw data and the log; the clean data are not changed."""
    study, log = Study(raw), Log(catalog)
    targets = resolve(study, catalog)
    seeded = {form: [dict(row) for row in rows] for form, rows in raw.items()}
    for defect_id, entry in catalog.items():
        if entry["stage"] == "raw":
            RAW[defect_id](RawEdit(defect_id, targets[defect_id], study, seeded, randomization, log))
            log.check_effect(defect_id)
    return seeded, log.rows


# ---------------------------------------------------------------- SDTM stage
@dataclass
class SdtmEdit:
    """One SDTM defect being injected."""

    defect_id: str
    target: Target
    domains: dict[str, list[Row]]
    subject: Subject  # reference dates of the subject, from the mapping
    log: Log

    @property
    def domain(self) -> str:
        return self.log.catalog[self.defect_id]["domain"]

    def rows(self, **values: object) -> list[Row]:
        found = [r for r in self.domains[self.domain] if r["USUBJID"] == self.subject.usubjid
                 and all(r[name] == value for name, value in values.items())]
        if not found:
            raise InjectionError(f"{self.defect_id}: {self.subject.usubjid} has no {self.domain} record with {values}")
        return found

    def event(self) -> Row:
        return self.rows(AESPID=self.target.record["AESPID"])[0]

    def change(self, row: Row, **values: object) -> None:
        key = sdtm_key(self.domain, row)
        for name, value in values.items():
            if row[name] != value:
                self.log.add(self.defect_id, self.subject.usubjid, name, key, "MODIFY", row[name], value)
                row[name] = value

    def change_start(self, row: Row, start: str) -> None:
        """Write AESTDTC and what the AE mapping derives from it."""
        self.change(row, AESTDTC=start, AESTDY=study_day_of(start, self.subject), EPOCH=epoch_by_date(start, self.subject))


SdtmChange = Callable[[SdtmEdit], None]
SDTM: dict[str, SdtmChange] = {}


def sdtm_defect(defect_id: str) -> Callable[[SdtmChange], SdtmChange]:
    def register(function: SdtmChange) -> SdtmChange:
        SDTM[defect_id] = function
        return function

    return register


@sdtm_defect("D09")
def severity_not_mapped(e: SdtmEdit) -> None:
    e.change(e.event(), AESEV="Leve")


@sdtm_defect("D10")
def date_without_padding(e: SdtmEdit) -> None:
    row = e.event()
    e.change_start(row, "-".join(str(int(part)) for part in row["AESTDTC"].split("-")))


@sdtm_defect("D11")
def unknown_subject(e: SdtmEdit) -> None:
    unknown = f"{STUDYID}-103-099"
    if any(r["USUBJID"] == unknown for r in e.domains["DM"]):
        raise InjectionError(f"D11: {unknown} exists in DM")
    before = {id(r): (r["AESEQ"], r) for r in e.domains["AE"]}
    # Without a DM record there are no reference dates, so nothing can be derived from them.
    e.change(e.event(), USUBJID=unknown, AESTDY=None, AEENDY=None, EPOCH="")
    add_seq(e.domains["AE"], "AE", lambda r: spid_order(r, "AE"))
    for old, row in before.values():
        if row["AESEQ"] != old:
            e.log.add("D11", e.subject.usubjid, "AESEQ", sdtm_key("AE", row), "MODIFY", old, row["AESEQ"])


@sdtm_defect("D12")
def repeated_sequence(e: SdtmEdit) -> None:
    first, second = sorted(e.rows(), key=lambda r: r["AESEQ"])[:2]
    e.change(second, AESEQ=first["AESEQ"])


@sdtm_defect("D13")
def sex_not_mapped(e: SdtmEdit) -> None:
    row = e.rows()[0]
    e.change(row, SEX={"F": "Female", "M": "Male"}[row["SEX"]])


def write_arm(e: SdtmEdit, arm: str) -> None:
    e.change(e.rows()[0], ARMCD=ARMCD.get(arm, ""), ARM=arm, ACTARMCD=ARMCD.get(arm, ""), ACTARM=arm)


@sdtm_defect("D14")
def no_arm(e: SdtmEdit) -> None:
    write_arm(e, "")


@sdtm_defect("D15")
def no_unit(e: SdtmEdit) -> None:
    e.change(e.rows(VISIT="BASELINE", VSTESTCD="PULSE")[0], VSORRESU="", VSSTRESU="")


@sdtm_defect("D16")
def fatal_not_serious(e: SdtmEdit) -> None:
    e.change(e.event(), AEOUT="FATAL")


@sdtm_defect("D17")
def wrong_term(e: SdtmEdit) -> None:
    e.change(e.event(), **code("MIGRANA", load_dictionary()))


@sdtm_defect("D18")
def other_arm(e: SdtmEdit) -> None:
    write_arm(e, next(arm for arm in ARMCD if arm != e.rows()[0]["ARM"]))


@sdtm_defect("D24")
def wrong_total(e: SdtmEdit) -> None:
    row = e.rows(VISIT="WEEK 4", QSTESTCD="TNSSTOT")[0]
    total = int(row["QSSTRESC"]) + 1
    e.change(row, QSSTRESC=str(total), QSSTRESN=total)


@sdtm_defect("D27")
def imputed_date(e: SdtmEdit) -> None:
    row = e.event()
    e.change_start(row, row["AESTDTC"] + "-01" * (3 - len(row["AESTDTC"].split("-"))))


@sdtm_defect("D28")
def day_zero(e: SdtmEdit) -> None:
    for row in e.rows():
        if row["VSDY"] is not None and row["VSDY"] >= 1:
            e.change(row, VSDY=row["VSDY"] - 1)


def read_domains(folder: Path) -> dict[str, list[Row]]:
    """Every domain as the mapping holds it: a null Char is "", a null Num is None."""
    out = {}
    for name, dataset in spec.load().items():
        document = json.loads((folder / f"{name.lower()}.json").read_text(encoding="ascii"))
        names = [column["name"] for column in document["columns"]]
        char = {v.name for v in dataset.variables if v.type == "Char"}
        out[name] = [{n: "" if v is None and n in char else v for n, v in zip(names, row)} for row in document["rows"]]
    return out


def inject_sdtm(domains: dict[str, list[Row]], study: Study, subjects: dict[str, Subject],
                catalog: dict[str, dict]) -> list[dict[str, str]]:
    """Change the SDTM datasets in place and return the log. Targets are resolved from the clean raw study."""
    log = Log(catalog)
    targets = resolve(study, catalog)
    for defect_id, entry in catalog.items():
        if entry["stage"] == "sdtm":
            target = targets[defect_id]
            subject = subjects["-".join((STUDYID, *target.subject))]
            SDTM[defect_id](SdtmEdit(defect_id, target, domains, subject, log))
            log.check_effect(defect_id)
    return log.rows


# ---------------------------------------------------------------- run
def main() -> None:
    parser = argparse.ArgumentParser(description="Inject the seeded defects of one stage and write the injection log.")
    parser.add_argument("--stage", choices=("raw", "sdtm"), required=True)
    parser.add_argument("--clean", type=Path, default=Path("data/raw/clean"), help="clean raw data; targets are resolved here")
    parser.add_argument("--randomization", type=Path, default=Path("data/raw/randomization_list.csv"))
    parser.add_argument("--seeded", type=Path, default=Path("data/raw/seeded"), help="raw stage: where the seeded raw data go")
    parser.add_argument("--post-query", type=Path, default=Path("output/queries/seeded/post_query_raw"),
                        help="sdtm stage: the raw data that were mapped")
    parser.add_argument("--sdtm", type=Path, default=Path("output/seeded"), help="SDTM datasets and injection_log.csv")
    args = parser.parse_args()
    catalog, raw = load_catalog(), read_raw(args.clean)
    log_path = args.sdtm / "injection_log.csv"
    if args.stage == "raw":
        seeded, log = inject_raw(raw, read_csv(args.randomization), catalog)
        for form, columns in read_columns().items():
            write_csv(args.seeded / f"{form}.csv", columns, seeded[form])
    else:
        log = read_csv(log_path)
        if any(row["STAGE"] == "sdtm" for row in log):
            raise InjectionError("the SDTM defects are already in the data; map the post-query raw data again first")
        domains = read_domains(args.sdtm)
        added = inject_sdtm(domains, Study(raw), load(args.post_query, args.randomization).subjects, catalog)
        for name in sorted({row["DOMAIN"] for row in added}):
            write_domain(spec.load()[name], domains[name], args.sdtm)
        log += added
    write_csv(log_path, LOG_COLUMNS, log)
    stage = [row for row in log if row["STAGE"] == args.stage]
    print(f"{len({row['DEFECT_ID'] for row in stage})} {args.stage} defects injected, {len(stage)} changes logged")


if __name__ == "__main__":
    main()
