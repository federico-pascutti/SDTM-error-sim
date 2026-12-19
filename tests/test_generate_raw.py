"""Protocol checks on the clean raw study, read back from the CSV files as text.

Expected values are written here by hand from study/protocol_summary.md and the approved simulation ranges.
Nothing expected is imported from the generator or its assumptions.
"""

import csv
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import pytest

from sdtm_error_sim.dates import age_at, parse_raw, study_day
from sdtm_error_sim.generate_raw import write_study

SEEDS = [20261218, 12345]
CRF_SPEC = Path(__file__).resolve().parents[1] / "study" / "crf_spec.csv"
FORMS = ["DM", "DS", "IE", "MH", "VS", "QS", "DA", "EX", "AE", "CM"]

SCREENED = (
    [("101", f"{n:03d}") for n in range(1, 23)]
    + [("102", f"{n:03d}") for n in range(1, 22)]
    + [("103", f"{n:03d}") for n in range(1, 22)]
)
SCREEN_FAILURES = {("101", "004"), ("101", "015"), ("102", "009"), ("103", "012")}
PERIODS = {
    "101": (date(2025, 9, 1), date(2025, 12, 31)),
    "102": (date(2025, 9, 1), date(2025, 12, 31)),
    "103": (date(2025, 3, 1), date(2025, 5, 31)),
}
CHRONIC = {
    "levotiroxina": "hipotiroidismo",
    "enalapril": "hipertensión arterial",
    "losartán": "hipertensión arterial",
    "metformina": "diabetes mellitus tipo 2",
    "atorvastatina": "dislipemia",
}
ACUTE = {"paracetamol", "ibuprofeno"}


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def subject(row):
    return row["SITEID"], row["SUBJID"]


def day(text):
    return parse_raw(text).to_date()


class Study:
    def __init__(self, folder):
        self.forms = {form: read_csv(folder / "clean" / f"{form}.csv") for form in FORMS}
        self.randomization = read_csv(folder / "randomization_list.csv")
        self.ds = {(subject(r), r["DSDECOD"]): r for r in self.forms["DS"]}
        self.consent = {
            subject(r): day(r["DSSTDAT"]) for r in self.forms["DS"] if r["DSDECOD"] == "INFORMED CONSENT OBTAINED"
        }
        self.randomized = {subject(r) for r in self.forms["DS"] if r["DSDECOD"] == "RANDOMIZED"}
        self.visits = defaultdict(dict)
        for row in self.forms["VS"]:
            self.visits[subject(row)][row["VISIT"]] = day(row["VSDAT"])

    def last_visit(self, key):
        return max(self.visits[key].values())


@pytest.fixture(scope="module", params=SEEDS)
def study(request, tmp_path_factory):
    folder = tmp_path_factory.mktemp("raw")
    write_study(folder, request.param)
    return Study(folder)


@pytest.fixture(scope="module")
def spec():
    return read_csv(CRF_SPEC)


def spec_rows(spec, form):
    return [r for r in spec if r["form"] == "ALL" or form in r["form"].split("; ")]


# ---------------------------------------------------------------- subjects and randomization
def test_counts(study):
    assert len(study.forms["DM"]) == 64
    assert sum(r["DSDECOD"] == "SCREEN FAILURE" for r in study.forms["DS"]) == 4
    assert len(study.randomized) == 60
    assert Counter(site for site, _ in study.randomized) == {"101": 20, "102": 20, "103": 20}
    used = [r for r in study.randomization if r["SUBJID"]]
    assert Counter(r["ARM"] for r in used) == {"FICT-001 10 mg": 30, "PLACEBO": 30}


def test_subject_numbers_and_roles(study):
    assert [subject(r) for r in study.forms["DM"]] == SCREENED
    final = {key: decod for key, decod in study.ds if study.ds[key, decod]["DSCAT"] == "DISPOSITION EVENT"}
    expected = {key: "COMPLETED" for key in SCREENED}
    expected |= {key: "SCREEN FAILURE" for key in SCREEN_FAILURES}
    expected |= {("102", "006"): "ADVERSE EVENT", ("103", "017"): "WITHDRAWAL BY SUBJECT"}
    assert final == expected
    assert study.randomized == set(SCREENED) - SCREEN_FAILURES
    assert len(study.forms["DS"]) == 64 + 60 + 64  # consent, randomization and one final event each


def test_eligibility_records(study):
    records = defaultdict(list)
    for r in study.forms["IE"]:
        records[subject(r)].append((r["VISIT"], r["IEYN"], r["IECAT"], r["IETESTCD"]))
    expected = {key: [("V1", "Y", "", ""), ("V2", "Y", "", "")] for key in SCREENED}
    expected["101", "004"] = [("V1", "N", "INCLUSION", "I5")]
    expected["101", "015"] = [("V1", "Y", "", ""), ("V2", "N", "INCLUSION", "I5")]
    expected["102", "009"] = [("V1", "N", "INCLUSION", "I4")]
    expected["103", "012"] = [("V1", "N", "EXCLUSION", "E2")]
    assert records == expected


def test_blocks_are_balanced_within_each_site(study):
    blocks = defaultdict(list)
    for r in study.randomization:
        blocks[r["SITEID"], r["BLOCK"]].append(r)
    for rows in blocks.values():
        assert Counter(r["ARM"] for r in rows) == {"FICT-001 10 mg": 2, "PLACEBO": 2}
        assert len({bool(r["SUBJID"]) for r in rows}) == 1  # a block is fully used or fully unused
    used = Counter(site for (site, _), rows in blocks.items() if rows[0]["SUBJID"])
    assert used == {"101": 5, "102": 5, "103": 5}


def test_randomization_list_matches_the_bottles(study):
    used = [r for r in study.randomization if r["SUBJID"]]
    assert sorted(subject(r) for r in used) == sorted(study.randomized)
    assert len({r["RANDNO"] for r in study.randomization}) == len(study.randomization)
    bottles = [r[f] for r in study.randomization for f in ("BOTTLE_V2", "BOTTLE_V3")]
    assert all(bottles) and len(set(bottles)) == len(bottles)
    dispensed = {(subject(r), r["VISIT"]): r["DAREFID"] for r in study.forms["DA"] if r["DATESTCD"] == "DISPAMT"}
    for r in used:
        assert dispensed[subject(r), "V2"] == r["BOTTLE_V2"]
        if "V3" in study.visits[subject(r)]:
            assert dispensed[subject(r), "V3"] == r["BOTTLE_V3"]
    run_in = [bottle for (_, visit), bottle in dispensed.items() if visit == "V1"]
    assert len(run_in) == len(set(run_in)) == 61  # 60 randomized plus 101-015
    assert not set(run_in) & set(bottles)


# ---------------------------------------------------------------- visits and dates
def test_visits_attended(study):
    expected = {key: ["V1", "V2", "V3", "V4"] for key in SCREENED}
    expected |= {key: ["V1"] for key in SCREEN_FAILURES}
    expected["101", "015"] = ["V1", "V2"]
    expected["102", "006"] = ["V1", "V2", "ET"]
    expected["103", "017"] = ["V1", "V2", "V3", "ET"]
    assert {key: list(visits) for key, visits in study.visits.items()} == expected


def test_every_form_uses_the_visit_date(study):
    for form, column in [("QS", "QSDAT"), ("DA", "DADAT"), ("IE", "IEDAT"), ("DS", "DSSTDAT")]:
        for r in study.forms[form]:
            assert day(r[column]) == study.visits[subject(r)][r["VISIT"]]


def test_visit_windows(study):
    for visits in study.visits.values():
        if "V2" not in visits:
            continue
        day1 = visits["V2"]
        assert -9 <= study_day(visits["V1"], day1) <= -5
        if "V3" in visits:
            assert 12 <= study_day(visits["V3"], day1) <= 18
        if "V4" in visits:
            assert 26 <= study_day(visits["V4"], day1) <= 32
        if "ET" in visits:
            assert visits["ET"] > max(d for visit, d in visits.items() if visit != "ET")


def test_dates_are_inside_the_site_period(study):
    columns = {
        "VS": ["VSDAT"], "QS": ["QSDAT"], "DA": ["DADAT"], "IE": ["IEDAT"], "DS": ["DSSTDAT"],
        "EX": ["EXSTDAT", "EXENDAT"], "AE": ["AESTDAT", "AEENDAT"],
    }
    for form, names in columns.items():
        for r in study.forms[form]:
            first, last = PERIODS[r["SITEID"]]
            for name in names:
                if not r[name]:
                    continue
                d = parse_raw(r[name])
                if d.is_complete:
                    assert first <= d.to_date() <= last
                else:
                    assert (first.year, first.month) <= (d.year, d.month) <= (last.year, last.month)


def test_dates_are_valid_and_partial_only_where_allowed(study, spec):
    partial = Counter()
    for form in FORMS:
        for field in spec_rows(spec, form):
            if field["type"] != "date":
                continue
            for value in (r[field["field"]] for r in study.forms[form]):
                if value and not parse_raw(value).is_complete:
                    assert "partial allowed" in field["format"]
                    assert parse_raw(value).month is not None  # section 11: month and year known
                    partial[field["field"]] += 1
    assert partial["MHSTDAT"] >= 3
    assert partial["AESTDAT"] >= 2


# ---------------------------------------------------------------- conformance with the CRF
def test_columns_follow_the_crf(study, spec):
    for form in FORMS:
        assert list(study.forms[form][0]) == [r["field"] for r in spec_rows(spec, form)]


def test_required_and_choice_values(study, spec):
    for form in FORMS:
        for field in spec_rows(spec, form):
            allowed = field["allowed_values"].split("; ")
            for r in study.forms[form]:
                value = r[field["field"]]
                assert value or field["required"] != "Y", (form, field["field"], r)
                if value and field["type"] == "choice":
                    assert value in allowed, (form, field["field"], r)


def test_conditional_fields(study):
    for form, ongoing, end in [("AE", "AEONGO", "AEENDAT"), ("MH", "MHONGO", "MHENDAT"), ("CM", "CMONGO", "CMENDAT")]:
        for r in study.forms[form]:
            assert (r[ongoing] == "N") == bool(r[end])
    for r in study.forms["VS"]:
        assert r["VSPOS"] == ("SITTING" if r["VSTESTCD"] in ("SYSBP", "DIABP", "PULSE") else "")


def test_log_lines_are_numbered_from_1(study):
    for form, column in [("AE", "AESPID"), ("MH", "MHSPID"), ("CM", "CMSPID")]:
        lines = defaultdict(list)
        for r in study.forms[form]:
            lines[subject(r)].append(r[column])
        for numbers in lines.values():
            assert numbers == [str(n) for n in range(1, len(numbers) + 1)]


# ---------------------------------------------------------------- demographics, vital signs and TNSS
def test_age_at_consent(study):
    for r in study.forms["DM"]:
        assert 18 <= age_at(day(r["BRTHDAT"]), study.consent[subject(r)]) <= 65


def test_vital_signs(study):
    sex = {subject(r): r["SEX"] for r in study.forms["DM"]}
    units = {"SYSBP": "mmHg", "DIABP": "mmHg", "PULSE": "beats/min", "TEMP": "C", "HEIGHT": "cm", "WEIGHT": "kg"}
    values = defaultdict(dict)
    for r in study.forms["VS"]:
        assert r["VSORRESU"] == units[r["VSTESTCD"]]
        assert r["VSTESTCD"] not in values[subject(r), r["VISIT"]]
        values[subject(r), r["VISIT"]][r["VSTESTCD"]] = float(r["VSORRES"])
    for (key, visit), v in values.items():
        tests = {"SYSBP", "DIABP", "PULSE", "TEMP"} | ({"HEIGHT", "WEIGHT"} if visit == "V1" else set())
        assert set(v) == tests
        assert 100 <= v["SYSBP"] <= 145 and 62 <= v["DIABP"] <= 92 and v["DIABP"] < v["SYSBP"]
        assert 58 <= v["PULSE"] <= 95 and 36.0 <= v["TEMP"] <= 37.4
        if visit == "V1":
            low, high = (150, 172) if sex[key] == "F" else (162, 188)
            assert low <= v["HEIGHT"] <= high
            assert 18.9 <= v["WEIGHT"] / (v["HEIGHT"] / 100) ** 2 <= 30.1  # the weight is rounded


def test_tnss(study):
    scores = defaultdict(dict)
    for r in study.forms["QS"]:
        assert r["QSTESTCD"] not in scores[subject(r), r["VISIT"]]
        scores[subject(r), r["VISIT"]][r["QSTESTCD"]] = int(r["QSORRES"])
    assert set(scores) == {(key, visit) for key, visits in study.visits.items() for visit in visits}
    for (key, visit), items in scores.items():
        assert set(items) == {"TNSS01", "TNSS02", "TNSS03", "TNSS04"}
        if visit in ("V1", "V2"):
            meets_i5 = sum(score >= 2 for score in items.values()) >= 3
            assert meets_i5 == ((key, visit) not in {(("101", "004"), "V1"), (("101", "015"), "V2")})


# ---------------------------------------------------------------- study drug
def test_exposure_intervals(study):
    doses = defaultdict(list)
    for r in study.forms["EX"]:
        doses[subject(r)].append((r["VISIT"], day(r["EXSTDAT"]), day(r["EXENDAT"])))
    assert set(doses) == study.randomized | {("101", "015")}
    for key, intervals in doses.items():
        visits = list(study.visits[key].items())
        assert len(intervals) == len(visits) - 1
        for (_, opened), (visit, closed), (ex_visit, start, end) in zip(visits, visits[1:], intervals):
            assert ex_visit == visit
            assert start == opened
            assert (closed - end).days == (0 if visit == "ET" else 1)


def test_tablet_counts(study):
    days = {
        (subject(r), r["VISIT"]): (day(r["EXENDAT"]) - day(r["EXSTDAT"])).days + 1 for r in study.forms["EX"]
    }
    bottles = defaultdict(dict)
    for r in study.forms["DA"]:
        assert r["DATESTCD"] not in bottles[subject(r), r["DAREFID"]]
        bottles[subject(r), r["DAREFID"]][r["DATESTCD"]] = (r["VISIT"], int(r["DAORRES"]))
    assert len(bottles) == len(study.forms["EX"])
    for (key, _), counts in bottles.items():
        opened, dispensed = counts["DISPAMT"]
        closed, returned = counts["RETAMT"]
        assert dispensed == (14 if opened == "V1" else 28)
        taken = dispensed - returned
        assert 85 * days[key, closed] <= 100 * taken <= 100 * days[key, closed]


# ---------------------------------------------------------------- medical history, adverse events and medications
def test_medical_history_starts_before_consent(study):
    rhinitis = set()
    for r in study.forms["MH"]:
        consent = study.consent[subject(r)]
        start = parse_raw(r["MHSTDAT"])
        if start.is_complete:
            assert start.to_date() < consent
        else:
            assert (start.year, start.month) < (consent.year, consent.month)
        if r["MHENDAT"]:
            end = day(r["MHENDAT"])
            assert (start.year, start.month, start.day or 1) <= (end.year, end.month, end.day)
            assert end < consent
        if r["MHTERM"] == "rinitis alérgica estacional":
            rhinitis.add(subject(r))
            assert r["MHONGO"] == "Y"
            assert (start.year + 2, start.month, start.day or 1) <= (consent.year, consent.month, consent.day)
    assert rhinitis == set(SCREENED)


def test_adverse_event_dates(study):
    for r in study.forms["AE"]:
        consent, last_visit = study.consent[subject(r)], study.last_visit(subject(r))
        start = parse_raw(r["AESTDAT"])
        if start.is_complete:
            assert consent <= start.to_date() <= last_visit
        else:
            assert (consent.year, consent.month) < (start.year, start.month) <= (last_visit.year, last_visit.month)
        if r["AEENDAT"]:
            end = day(r["AEENDAT"])
            assert (start.year, start.month, start.day or 1) <= (end.year, end.month, end.day)
            assert end <= last_visit
        assert (r["AEOUT"] == "RECOVERED/RESOLVED") == (r["AEONGO"] == "N")


def test_adverse_event_profile(study):
    arm = {subject(r): r["ARM"] for r in study.randomization if r["SUBJID"]}
    events = Counter(arm[subject(r)] for r in study.forms["AE"])
    assert 1 <= events["PLACEBO"] / 30 < events["FICT-001 10 mg"] / 30 <= 2
    terms = [term for term, _ in Counter(r["AETERM"] for r in study.forms["AE"]).most_common(2)]
    assert set(terms) == {"somnolencia", "cefalea"}
    seen = [(subject(r), r["AETERM"]) for r in study.forms["AE"]]
    assert len(seen) == len(set(seen))
    for r in study.forms["AE"]:
        assert r["AESER"] == "N"
        assert not any(r[f] for f in ("AESDTH", "AESLIFE", "AESHOSP", "AESDISAB", "AESCONG", "AESMIE"))


def test_adverse_event_discontinuation(study):
    withdrawn = [r for r in study.forms["AE"] if r["AEACN"] == "DRUG WITHDRAWN"]
    assert [subject(r) for r in withdrawn] == [("102", "006")]
    event = withdrawn[0]
    assert (event["AETERM"], event["AESEV"], event["AEREL"]) == ("somnolencia", "SEVERE", "RELATED")
    assert all(r["AEACN"] == "DOSE NOT CHANGED" for r in study.forms["AE"] if r is not event)
    disposition = study.ds[("102", "006"), "ADVERSE EVENT"]
    stop = day(disposition["DSSTDAT"])
    assert disposition["VISIT"] == "ET"
    assert study.visits["102", "006"]["V2"] <= day(event["AESTDAT"]) < stop
    assert max(day(r["EXENDAT"]) for r in study.forms["EX"] if subject(r) == ("102", "006")) == stop


def test_medications_agree_with_the_other_forms(study):
    conditions = {(subject(r), r["MHTERM"]): r for r in study.forms["MH"]}
    events = {(subject(r), r["AETERM"]): r for r in study.forms["AE"]}
    treated = set()
    for r in study.forms["CM"]:
        key, name = subject(r), r["CMTRT"]
        v1 = study.visits[key]["V1"]
        if name in CHRONIC:
            assert r["CMINDC"] == CHRONIC[name]
            condition = conditions[key, r["CMINDC"]]
            assert condition["MHONGO"] == "Y" and r["CMONGO"] == "Y"
            start = parse_raw(condition["MHSTDAT"])
            cm_start = day(r["CMSTDAT"])
            assert (start.year, start.month, start.day or 1) < (cm_start.year, cm_start.month, cm_start.day)
            assert cm_start < v1
            treated.add((key, r["CMINDC"]))
        elif name in ACUTE:
            event = events[key, r["CMINDC"]]
            assert day(event["AESTDAT"]) <= day(r["CMSTDAT"]) <= day(r["CMENDAT"]) <= day(event["AEENDAT"])
        else:  # the only prohibited medication, inside its 10-day washout
            assert (key, name) == (("103", "012"), "loratadina")
            assert 3 <= (v1 - day(r["CMENDAT"])).days <= 8
            assert day(r["CMSTDAT"]) <= day(r["CMENDAT"])
    assert sum(r["CMTRT"] == "loratadina" for r in study.forms["CM"]) == 1
    assert treated == {(key, term) for key, term in conditions if term in CHRONIC.values()}


# ---------------------------------------------------------------- files
def test_same_seed_gives_identical_files(tmp_path):
    write_study(tmp_path / "a", 20261218)
    write_study(tmp_path / "b", 20261218)
    write_study(tmp_path / "c", 12345)
    files = sorted(p.relative_to(tmp_path / "a") for p in (tmp_path / "a").rglob("*.csv"))
    assert len(files) == 11
    for name in files:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
        assert (tmp_path / "a" / name).read_bytes() != (tmp_path / "c" / name).read_bytes()
