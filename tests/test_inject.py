"""The injected defects follow the catalog wording. Expected values are recomputed here from the clean data."""

import copy
from datetime import date, timedelta
from pathlib import Path

import pytest

from sdtm_error_sim import inject
from sdtm_error_sim.edit_checks import Study, read_raw, run_checks
from sdtm_error_sim.generate_raw import read_columns, write_csv
from sdtm_error_sim.sdtm import spec
from sdtm_error_sim.sdtm.common import load, read_csv
from sdtm_error_sim.sdtm.run import write_study
from sdtm_error_sim.sdtm.write import write_domain
from sdtm_error_sim.site_responses import answer

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
CATALOG = inject.load_catalog()
CODING = {"AELLT", "AELLTCD", "AEDECOD", "AEPTCD", "AEHLT", "AEHLTCD"}  # the terms differ only up to the HLT level
ARM = {"ARMCD", "ARM", "ACTARMCD", "ACTARM"}
# docs/scoring_readings.md: the variables that each SDTM-stage defect changes.
CHANGED = {
    "D09": {"AESEV"}, "D10": {"AESTDTC", "AESTDY", "EPOCH"}, "D11": {"USUBJID", "AESTDY", "AEENDY", "EPOCH"},
    "D12": {"AESEQ"}, "D13": {"SEX"}, "D14": ARM, "D15": {"VSORRESU", "VSSTRESU"}, "D16": {"AEOUT"}, "D17": CODING, "D18": ARM,
    "D24": {"QSSTRESC", "QSSTRESN"}, "D27": {"AESTDTC", "AESTDY", "EPOCH"}, "D28": {"VSDY"},
}


def day(text: str) -> date:
    d, m, y = text.split("-")
    return date(int(y), MONTHS.index(m) + 1, int(d))


class Run:
    """The seeded study up to the SDTM defects, in a temporary folder."""

    def __init__(self, study_dirs, folder: Path):
        self.clean = read_raw(study_dirs["raw"])
        self.randomization = read_csv(study_dirs["randomization"])
        self.study = Study(self.clean)
        self.targets = inject.resolve(self.study, CATALOG)
        self.seeded, self.raw_log = inject.inject_raw(self.clean, self.randomization, CATALOG)
        queries, _ = run_checks(self.seeded)
        _, _, self.after = answer(self.seeded, self.clean, queries)
        for form, columns in read_columns().items():
            write_csv(folder / "raw" / f"{form}.csv", columns, self.after[form])
        write_study(folder / "raw", study_dirs["randomization"], folder / "sdtm")
        self.folder = folder / "sdtm"
        self.before = inject.read_domains(self.folder)
        self.domains = copy.deepcopy(self.before)
        self.subjects = load(folder / "raw", study_dirs["randomization"]).subjects
        self.sdtm_log = inject.inject_sdtm(self.domains, self.study, self.subjects, CATALOG)

    def subject(self, defect: str) -> tuple[str, str]:
        return self.targets[defect].subject

    def usubjid(self, defect: str) -> str:
        return "-".join(("FICT-RHI-201", *self.subject(defect)))

    def raw(self, data: dict, form: str, subject: tuple[str, str], **values: str) -> list[dict]:
        return [r for r in data[form] if (r["SITEID"], r["SUBJID"]) == subject and all(r[k] == v for k, v in values.items())]

    def pair(self, defect: str, **values: str) -> tuple[dict, dict]:
        """The clean and the seeded version of one raw record."""
        form = CATALOG[defect]["domain"]
        return tuple(self.raw(data, form, self.subject(defect), **values)[0] for data in (self.clean, self.seeded))

    def day1(self, defect: str) -> date:
        return day(self.raw(self.clean, "DS", self.subject(defect), DSDECOD="RANDOMIZED")[0]["DSSTDAT"])

    def log(self, defect: str) -> list[dict]:
        return [r for r in self.raw_log + self.sdtm_log if r["DEFECT_ID"] == defect]


@pytest.fixture(scope="module")
def run(study_dirs, tmp_path_factory) -> Run:
    return Run(study_dirs, tmp_path_factory.mktemp("seeded"))


# ---------------------------------------------------------------- targets
def test_every_catalog_entry_has_one_function():
    for stage, functions in (("raw", inject.RAW), ("sdtm", inject.SDTM)):
        assert set(functions) == {d for d, entry in CATALOG.items() if entry["stage"] == stage}
    assert set(inject.NEEDS) == {d for d, entry in CATALOG.items() if "needs" in entry["target"]}


def test_every_defect_has_its_own_subject(run):
    subjects = [t.subject for t in run.targets.values()] + [run.targets["D22"].source]
    assert len(CATALOG) == 29 and len(set(subjects)) == 30


def test_subjects_are_of_the_site_and_type_of_the_catalog(run):
    for defect, target in run.targets.items():
        wanted = CATALOG[defect]["target"]
        assert wanted["site"] in ("any", target.subject[0])
        event = {"randomized_completer": "COMPLETED", "discontinued_ae": "ADVERSE EVENT"}[wanted["subject_type"]]
        assert run.raw(run.clean, "DS", target.subject, DSDECOD=event)


def test_d27_is_resolved_first(run):
    first = min((r["SITEID"], r["SUBJID"]) for r in run.clean["AE"] if r["AESTDAT"].startswith("UN-"))
    assert run.subject("D27") == first


def test_target_without_a_subject_stops(run):
    raw = {form: [dict(r) for r in rows] for form, rows in run.clean.items()}
    for r in raw["AE"]:
        r["AESTDAT"] = r["AESTDAT"].replace("UN-", "01-")
    with pytest.raises(inject.InjectionError, match="D27"):
        inject.resolve(Study(raw), CATALOG)


def test_change_without_effect_stops(run):
    raw = {form: [dict(r) for r in rows] for form, rows in run.clean.items()}
    run.raw(raw, "VS", run.subject("D20"), VISIT="V2", VSTESTCD="DIABP")[0]["VSORRES"] = "77"
    with pytest.raises(inject.InjectionError, match="D20"):
        inject.inject_raw(raw, run.randomization, CATALOG)


# ---------------------------------------------------------------- raw stage
def test_value_errors(run):
    old, new = run.pair("D01", VISIT="V3", VSTESTCD="SYSBP")
    assert float(new["VSORRES"]) == float(old["VSORRES"]) * 10
    old, new = run.pair("D06", VISIT="V1", VSTESTCD="WEIGHT")
    assert float(new["VSORRES"]) == pytest.approx(float(old["VSORRES"]) / 10)
    old, new = run.pair("D20", VISIT="V2", VSTESTCD="DIABP")
    assert new["VSORRES"] == old["VSORRES"][1] + old["VSORRES"][0] != old["VSORRES"]
    old, new = run.pair("D29", VISIT="V4", VSTESTCD="TEMP")
    assert float(new["VSORRES"]) == pytest.approx(float(old["VSORRES"]) * 1.8 + 32, abs=0.051) and new["VSORRESU"] == "C"


def test_date_errors(run):
    first = next(r for r in run.raw(run.clean, "AE", run.subject("D02")) if r["AEONGO"] == "N")
    _, new = run.pair("D02", AESPID=first["AESPID"])
    assert day(new["AEENDAT"]) == day(first["AESTDAT"]) - timedelta(days=5)
    rows = run.raw(run.seeded, "VS", run.subject("D04"), VISIT="V3")
    assert {day(r["VSDAT"]) for r in rows} == {run.day1("D04") + timedelta(days=24)}
    old, new = run.pair("D21", AESPID=run.targets["D21"].record["AESPID"])
    assert day(old["AESTDAT"]) >= run.day1("D21") + timedelta(days=10)
    assert day(new["AESTDAT"]) == day(old["AESTDAT"]) - timedelta(days=10)
    stop = run.raw(run.clean, "DS", run.subject("D08"), DSDECOD="ADVERSE EVENT")[0]["DSSTDAT"]
    last = max(run.raw(run.seeded, "EX", run.subject("D08")), key=lambda r: day(r["EXSTDAT"]))
    assert day(last["EXENDAT"]) == day(stop) + timedelta(days=5)


def test_blank_severity(run):
    old, new = run.pair("D03")
    assert old["AESEV"] and new == old | {"AESEV": ""}


def test_added_records(run):
    for defect in ("D05", "D07", "D19"):
        form = CATALOG[defect]["domain"]
        assert len(run.raw(run.seeded, form, run.subject(defect))) == len(run.raw(run.clean, form, run.subject(defect))) + 1
    event = run.raw(run.seeded, "AE", run.subject("D05"))[-1]
    history = run.raw(run.clean, "MH", run.subject("D05"), MHTERM=event["AETERM"], MHSTDAT=event["AESTDAT"])
    assert history[0]["MHONGO"] == "Y" and not event["AESTDAT"].startswith("UN")
    assert (event["AESEV"], event["AESER"], event["AEREL"], event["AEACN"], event["AEONGO"], event["AEOUT"]) == (
        "MILD", "N", "NOT RELATED", "NOT APPLICABLE", "Y", "NOT RECOVERED/NOT RESOLVED")
    first, second = run.raw(run.seeded, "VS", run.subject("D07"), VISIT="V4", VSTESTCD="PULSE")
    assert second == first | {"VSORRES": str(int(first["VSORRES"]) + 4)}
    drug = run.raw(run.seeded, "CM", run.subject("D19"))[-1]
    assert (drug["CMTRT"], drug["CMINDC"], drug["CMDSTXT"], drug["CMDOSU"], drug["CMDOSFRQ"], drug["CMROUTE"]) == (
        "prednisona", "dermatitis", "20", "mg", "QD", "ORAL")
    assert [day(drug[n]) for n in ("CMSTDAT", "CMENDAT")] == [run.day1("D19") + timedelta(days=n) for n in (7, 11)]


def test_copied_demographics(run):
    source = run.raw(run.clean, "DM", run.targets["D22"].source)[0]
    old, new = run.pair("D22")
    assert new == old | {name: source[name] for name in ("BRTHDAT", "SEX", "RACE", "ETHNIC")}
    assert {r["RELATED_USUBJID"] for r in run.log("D22")} == {"-".join(("FICT-RHI-201", *run.targets["D22"].source))}


def test_low_symptoms_at_baseline(run):
    rows = run.raw(run.seeded, "QS", run.subject("D23"), VISIT="V2")
    assert len(rows) == 4 and sum(r["QSORRES"] in ("2", "3") for r in rows) == 2


def test_bottle_of_the_other_arm(run):
    arm = next(r["ARM"] for r in run.randomization if (r["SITEID"], r["SUBJID"]) == run.subject("D25"))
    _, new = run.pair("D25", VISIT="V3", DATESTCD="DISPAMT")
    owner = next(r for r in run.randomization if new["DAREFID"] in (r["BOTTLE_V2"], r["BOTTLE_V3"]))
    assert owner["ARM"] != arm and owner["SUBJID"] == "" and owner["SITEID"] == run.subject("D25")[0]


def test_missing_page(run):
    assert run.raw(run.clean, "QS", run.subject("D26"), VISIT="V3")
    assert not run.raw(run.seeded, "QS", run.subject("D26"), VISIT="V3")


def test_only_target_subjects_change_in_the_raw_data(run):
    touched = {(run.subject(d), entry["domain"]) for d, entry in CATALOG.items() if entry["stage"] == "raw"}
    for form, rows in run.clean.items():
        kept = [r for r in rows if ((r["SITEID"], r["SUBJID"]), form) not in touched]
        assert kept == [r for r in run.seeded[form] if ((r["SITEID"], r["SUBJID"]), form) not in touched]


def test_logged_changes_explain_every_raw_difference(run):
    """Undoing the logged changes gives the clean data back."""
    for form, rows in run.seeded.items():
        clean = [tuple(r.items()) for r in run.clean[form]]
        differences = [r for r in rows if tuple(r.items()) not in clean]
        logged = [r for r in run.raw_log if r["DOMAIN"] == form and r["ACTION"] != "DELETE"]
        assert len(differences) == len({(r["USUBJID"], r["RECORD_KEY"], r["ACTION"]) for r in logged})


def test_queries_repair_the_raw_data_they_ask_about(run):
    """After the site responses, every record is clean or belongs to a raw defect."""
    raw_subjects = {run.subject(d) for d, entry in CATALOG.items() if entry["stage"] == "raw"}
    for form, rows in run.after.items():
        different = [r for r in rows if r not in run.clean[form]]
        assert {(r["SITEID"], r["SUBJID"]) for r in different} <= raw_subjects


# ---------------------------------------------------------------- SDTM stage
def test_sdtm_defects_change_the_documented_variables(run):
    for defect, expected in CHANGED.items():
        rows = run.log(defect)
        target = {r["RECORD_KEY"] for r in rows if r["ROLE"] == "seeded"}
        assert {r["VARIABLE"] for r in rows if r["RECORD_KEY"] in target} == expected, defect
        assert len(target) == 1 or defect == "D28"
        assert {r["VARIABLE"] for r in rows if r["RECORD_KEY"] not in target} <= ({"AESEQ"} if defect == "D11" else set())


def test_only_logged_cells_change_in_sdtm(run):
    logged = {(r["USUBJID"], r["DOMAIN"], r["RECORD_KEY"], r["VARIABLE"]) for r in run.sdtm_log}
    changed = set()
    for name, rows in run.before.items():
        now = {(r.get("USUBJID"), inject.sdtm_key(name, r)): r for r in run.domains[name]}
        assert len(now) == len(rows)
        for r in rows:
            identity = (r.get("USUBJID"), inject.sdtm_key(name, r))
            new = now.get(identity) or now[("FICT-RHI-201-103-099", identity[1])]
            changed |= {(identity[0], name, identity[1], variable) for variable in r if r[variable] != new[variable]}
    assert changed == logged


def record(run, defect, domains, **values):
    return next(r for r in domains[CATALOG[defect]["domain"]] if r["USUBJID"] == run.usubjid(defect)
                and all(r[k] == v for k, v in values.items()))


def test_codes_and_arms(run):
    assert record(run, "D09", run.domains, AESEV="Leve")
    old, new = (record(run, "D13", d) for d in (run.before, run.domains))
    assert (old["SEX"], new["SEX"]) in (("F", "Female"), ("M", "Male"))
    assert [record(run, "D14", run.domains)[v] for v in (*sorted(ARM), "ARMNRS")] == [""] * 5
    old, new = (record(run, "D18", d) for d in (run.before, run.domains))
    assert {old["ARMCD"], new["ARMCD"]} == {"FICT001", "PLACEBO"} and new["ACTARM"] == new["ARM"] != old["ARM"]
    fatal = record(run, "D16", run.domains, AEOUT="FATAL")
    assert fatal["AESER"] == "N" and fatal["AESDTH"] == ""
    assert record(run, "D17", run.domains, AETERM="cefalea", AEDECOD="FAKE MIGRAINE")


def test_dates_are_derived_again(run):
    key = run.targets["D10"].record["AESPID"]
    old, new = (record(run, "D10", d, AESPID=key) for d in (run.before, run.domains))
    y, m, d = old["AESTDTC"].split("-")
    assert new["AESTDTC"] == f"{y}-{int(m)}-{int(d)}" != old["AESTDTC"]
    assert new["AESTDY"] is None and new["EPOCH"] == ""
    key = run.targets["D27"].record["AESPID"]
    old, new = (record(run, "D27", d, AESPID=key) for d in (run.before, run.domains))
    assert len(old["AESTDTC"]) == 7 and new["AESTDTC"] == old["AESTDTC"] + "-01"
    gap = (date.fromisoformat(new["AESTDTC"]) - run.day1("D27")).days
    assert new["AESTDY"] == (gap + 1 if gap >= 0 else gap) and new["EPOCH"] != ""


def test_orphan_event(run):
    orphans = [r for r in run.domains["AE"] if r["USUBJID"] == "FICT-RHI-201-103-099"]
    assert len(orphans) == 1 and orphans[0]["AESEQ"] == 1
    left = [r["AESEQ"] for r in run.domains["AE"] if r["USUBJID"] == run.usubjid("D11")]
    assert left == list(range(1, len(left) + 1))


def test_sequence_unit_and_total(run):
    assert [r["AESEQ"] for r in run.domains["AE"] if r["USUBJID"] == run.usubjid("D12")][:2] == [1, 1]
    pulse = record(run, "D15", run.domains, VISIT="BASELINE", VSTESTCD="PULSE")
    assert pulse["VSORRESU"] == pulse["VSSTRESU"] == "" and pulse["VSSTRESN"] is not None
    mine = [r for r in run.domains["QS"] if r["USUBJID"] == run.usubjid("D24") and r["VISIT"] == "WEEK 4"]
    total = next(r for r in mine if r["QSTESTCD"] == "TNSSTOT")
    assert total["QSSTRESN"] == 1 + sum(r["QSSTRESN"] for r in mine if r is not total)
    assert total["QSSTRESC"] == str(int(total["QSSTRESN"])) and total["QSORRES"] == ""


def test_day_zero(run):
    for r in run.domains["VS"]:
        if r["USUBJID"] == run.usubjid("D28"):
            gap = (date.fromisoformat(r["VSDTC"]) - run.day1("D28")).days
            assert r["VSDY"] == gap


def test_rewriting_a_dataset_changes_nothing(run, tmp_path):
    for name, rows in run.before.items():
        write_domain(spec.load()[name], rows, tmp_path)
    assert inject.read_domains(tmp_path) == run.before
