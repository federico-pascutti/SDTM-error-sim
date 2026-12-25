"""One test per SDTM domain on a freshly generated and mapped study (fixtures in conftest.py).

Expected values are protocol literals (study/protocol_summary.md) or rules from spec/mapping_spec.csv checked
against the raw input. No value is read off the generated data and written here.
"""

import csv
import re
from collections import Counter, defaultdict
from datetime import date

from sdtm_error_sim.dates import age_at, parse_raw

STUDYID = "FICT-RHI-201"
SCREENED = (
    [f"101-{n:03d}" for n in range(1, 23)]
    + [f"102-{n:03d}" for n in range(1, 22)]
    + [f"103-{n:03d}" for n in range(1, 22)]
)
SCREEN_FAILURES = {"101-004": ("I5", "V1"), "101-015": ("I5", "V2"), "102-009": ("I4", "V1"), "103-012": ("E2", "V1")}
V1_FAILURES = {"101-004", "102-009", "103-012"}
COUNTRY = {"101": "ARG", "102": "CHL", "103": "MEX"}
VISIT = {"V1": (1, "SCREENING"), "V2": (2, "BASELINE"), "V3": (3, "WEEK 2"), "V4": (4, "WEEK 4"),
         "ET": (90, "EARLY TERMINATION")}
FAKE_CODE = re.compile(r"9[0-9]{7}")


def u(site_subject: str) -> str:
    return f"{STUDYID}-{site_subject}"


def raw(dirs, form: str) -> list[dict[str, str]]:
    with (dirs["raw"] / f"{form}.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def randomization(dirs) -> dict[str, str]:
    with dirs["randomization"].open(newline="", encoding="utf-8") as f:
        return {u(f"{r['SITEID']}-{r['SUBJID']}"): r["ARM"] for r in csv.DictReader(f) if r["SUBJID"]}


def raw_usubjid(r: dict[str, str]) -> str:
    return f"{r['STUDYID']}-{r['SITEID']}-{r['SUBJID']}"


def to_iso(raw_date: str) -> str:
    d = parse_raw(raw_date)
    if d.month is None:
        return f"{d.year:04d}"
    if d.day is None:
        return f"{d.year:04d}-{d.month:02d}"
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"


def by_subject(rows) -> dict[str, list[dict]]:
    out = defaultdict(list)
    for r in rows:
        out[r["USUBJID"]].append(r)
    return out


def check_seq(rows, domain: str) -> None:
    for subject_rows in by_subject(rows).values():
        assert sorted(r[f"{domain}SEQ"] for r in subject_rows) == list(range(1, len(subject_rows) + 1))


def test_dm(sdtm, study_dirs):
    dm = {r["USUBJID"]: r for r in sdtm["DM"]}
    assert sorted(dm) == sorted(u(s) for s in SCREENED)
    assert len({r["SUBJID"] for r in dm.values()}) == len(SCREENED)  # unique within the study
    arms = randomization(study_dirs)
    for key, r in dm.items():
        site, subj = key.split("-")[-2:]
        failure = f"{site}-{subj}" in SCREEN_FAILURES
        assert (r["STUDYID"], r["DOMAIN"], r["SITEID"], r["SUBJID"]) == (STUDYID, "DM", site, f"{site}-{subj}")
        assert r["COUNTRY"] == COUNTRY[site]
        assert r["ARMNRS"] == ("SCREEN FAILURE" if failure else None)
        assert r["AGEU"] == "YEARS" and 18 <= r["AGE"] <= 65
        assert r["AGE"] == age_at(date.fromisoformat(r["BRTHDTC"]), date.fromisoformat(r["RFICDTC"]))
        assert r["DMDTC"] == r["RFICDTC"] and r["DTHFL"] is None
        if failure:
            assert r["ARM"] is r["ARMCD"] is r["ACTARM"] is r["ACTARMCD"] is None
            assert r["RFSTDTC"] is None and r["RFENDTC"] is None
        else:
            assert r["ARM"] == arms[key] and r["ACTARM"] == r["ARM"]
            assert r["ARMCD"] == {"FICT-001 10 mg": "FICT001", "PLACEBO": "PLACEBO"}[r["ARM"]] == r["ACTARMCD"]
    randomized = [r for r in dm.values() if r["ARMCD"]]
    assert Counter(r["ARM"] for r in randomized) == {"FICT-001 10 mg": 30, "PLACEBO": 30}
    assert Counter(r["SITEID"] for r in randomized) == {"101": 20, "102": 20, "103": 20}
    # Reference dates follow their rules against the raw EX and DS forms.
    ex = by_subject([{"USUBJID": raw_usubjid(r), "start": to_iso(r["EXSTDAT"]), "end": to_iso(r["EXENDAT"])}
                     for r in raw(study_dirs, "EX")])
    randomized_on = {raw_usubjid(r): to_iso(r["DSSTDAT"]) for r in raw(study_dirs, "DS") if r["DSDECOD"] == "RANDOMIZED"}
    for key, r in dm.items():
        intervals = sorted((e["start"], e["end"]) for e in ex.get(key, []))
        if key in {u(s) for s in V1_FAILURES}:
            assert intervals == []
            assert [r[v] for v in ("RFSTDTC", "RFENDTC", "RFXSTDTC", "RFXENDTC")] == [None] * 4
            continue
        assert r["RFXSTDTC"] == intervals[0][0] and r["RFXENDTC"] == max(e for _, e in intervals)
        if key == u("101-015"):
            assert len(intervals) == 1  # run-in only
            assert r["RFSTDTC"] is None and r["RFENDTC"] is None
        else:
            assert r["RFSTDTC"] == intervals[1][0] == randomized_on[key]
            assert r["RFENDTC"] == max(e for _, e in intervals[1:])


def test_ie(sdtm):
    got = {(r["USUBJID"], r["IETESTCD"], r["IECAT"], r["IEORRES"], r["IESTRESC"], r["VISITNUM"], r["VISIT"])
           for r in sdtm["IE"]}
    expected = set()
    for subject, (code, visit) in SCREEN_FAILURES.items():
        result = "N" if code.startswith("I") else "Y"
        category = "INCLUSION" if code.startswith("I") else "EXCLUSION"
        expected.add((u(subject), code, category, result, result, *VISIT[visit]))
    assert got == expected
    assert {r["USUBJID"]: r["EPOCH"] for r in sdtm["IE"]}[u("101-015")] == "RUN-IN"
    check_seq(sdtm["IE"], "IE")


def test_mh(sdtm, study_dirs):
    rows = sdtm["MH"]
    assert len(rows) == len(raw(study_dirs, "MH"))
    rf = {r["USUBJID"]: r["RFICDTC"] for r in sdtm["DM"]}
    day1 = {r["USUBJID"]: r["RFSTDTC"] for r in sdtm["DM"]}
    for r in rows:
        assert r["MHTERM"].isascii()
        assert r["MHDTC"] == rf[r["USUBJID"]]
        assert r["MHSTDTC"] < r["MHDTC"]  # medical history starts before consent (protocol section 7)
        for day, dtc in (("MHSTDY", "MHSTDTC"), ("MHENDY", "MHENDTC")):
            assert (r[day] is None) == (len(r[dtc] or "") < 10 or day1[r["USUBJID"]] is None)
        assert r["MHSTDY"] is None or r["MHSTDY"] < 0  # starts before consent, so before Day 1
        if r["MHENRTPT"] == "ONGOING":
            assert r["MHENDTC"] is None and r["MHENTPT"] == r["MHDTC"]
        else:
            assert r["MHENRTPT"] is None and r["MHENDTC"] is not None and r["MHENTPT"] is None
    assert sum(len(r["MHSTDTC"]) < 10 for r in rows) >= 3  # protocol section 11
    check_seq(rows, "MH")


def test_ae(sdtm, study_dirs):
    rows = sdtm["AE"]
    assert len(rows) == len(raw(study_dirs, "AE"))
    uncoded = (study_dirs["out"] / "uncoded_terms.csv").read_text(encoding="utf-8").splitlines()
    assert uncoded == ["USUBJID,AESPID,AETERM"]
    rf = {r["USUBJID"]: r for r in sdtm["DM"]}
    for r in rows:
        assert r["AETERM"].isascii()
        for var in ("AELLT", "AEDECOD", "AEHLT", "AEHLGT", "AEBODSYS", "AESOC"):
            assert r[var].startswith("FAKE ")
        for var in ("AELLTCD", "AEPTCD", "AEHLTCD", "AEHLGTCD", "AEBDSYCD", "AESOCCD"):
            assert FAKE_CODE.fullmatch(str(r[var]))
        assert r["AEBODSYS"] == r["AESOC"] and r["AEBDSYCD"] == r["AESOCCD"]
        assert r["AESTDTC"][:10] >= rf[r["USUBJID"]]["RFICDTC"][: len(r["AESTDTC"])]  # collected from consent
        partial = len(r["AESTDTC"]) < 10
        assert (r["AESTDY"] is None) == (partial or rf[r["USUBJID"]]["RFSTDTC"] is None)
        assert (r["EPOCH"] is None) == partial
        if r["AESER"] == "N":
            assert all(r[v] is None for v in ("AESCONG", "AESDISAB", "AESDTH", "AESHOSP", "AESLIFE", "AESMIE"))
        if r["AEENRTPT"] == "ONGOING":
            assert r["AEENDTC"] is None and r["AEENTPT"] is not None
    assert sum(len(r["AESTDTC"]) < 10 for r in rows) >= 2  # protocol section 11
    withdrawn = [r for r in rows if r["AEACN"] == "DRUG WITHDRAWN"]
    assert [r["USUBJID"] for r in withdrawn] == [u("102-006")]  # protocol section 11
    assert any(r["USUBJID"] == u("102-006") and r["DSDECOD"] == "ADVERSE EVENT" for r in sdtm["DS"])
    check_seq(rows, "AE")


def test_cm(sdtm, study_dirs):
    rows = sdtm["CM"]
    assert len(rows) == len(raw(study_dirs, "CM"))
    rf = {r["USUBJID"]: r["RFICDTC"] for r in sdtm["DM"]}
    for r in rows:
        assert r["CMTRT"].isascii() and r["CMINDC"].isascii()
        assert (r["CMDOSE"] is None) != (r["CMDOSTXT"] is None)
        if len(r["CMSTDTC"]) == 10 and r["CMSTDTC"] < rf[r["USUBJID"]]:
            assert r["EPOCH"] is None  # prior medication
        if r["CMENRTPT"] == "ONGOING":
            assert r["CMENDTC"] is None and r["CMENTPT"] is not None
    check_seq(rows, "CM")


def test_ex(sdtm, study_dirs):
    rows = sdtm["EX"]
    assert len(rows) == len(raw(study_dirs, "EX"))
    arms = randomization(study_dirs)
    for subject_rows in by_subject(rows).values():
        subject_rows.sort(key=lambda r: r["EXSTDTC"])
        run_in, double_blind = subject_rows[0], subject_rows[1:]
        assert (run_in["EXTRT"], run_in["EXDOSE"], run_in["EPOCH"]) == ("PLACEBO", 0, "RUN-IN")
        key = run_in["USUBJID"]
        if key == u("101-015"):
            assert double_blind == [] and run_in["EXSTDY"] is None
            continue
        assert -9 <= run_in["EXSTDY"] <= -5 and run_in["EXENDY"] == -1  # run-in V1 to the day before V2
        assert double_blind[0]["EXSTDY"] == 1  # Day 1 = first double-blind dose
        expected = {"FICT-001 10 mg": ("FICT-001", 10), "PLACEBO": ("PLACEBO", 0)}[arms[key]]
        for r in double_blind:
            assert (r["EXTRT"], r["EXDOSE"], r["EPOCH"]) == (*expected, "TREATMENT")
    for r in rows:
        assert (r["EXDOSU"], r["EXDOSFRM"], r["EXDOSFRQ"], r["EXROUTE"]) == ("mg", "TABLET", "QD", "ORAL")
    check_seq(rows, "EX")


def test_da(sdtm, study_dirs):
    rows = sdtm["DA"]
    assert len(rows) == len(raw(study_dirs, "DA"))
    for r in rows:
        assert r["DATEST"] == {"DISPAMT": "Dispensed Amount", "RETAMT": "Returned Amount"}[r["DATESTCD"]]
        assert r["DASTRESN"] == int(r["DAORRES"]) and r["DASTRESC"] == r["DAORRES"]
        assert r["DAORRESU"] == r["DASTRESU"] == "TABLET"
        assert (r["VISITNUM"], r["VISIT"]) in VISIT.values()
    check_seq(rows, "DA")


def test_vs(sdtm, study_dirs):
    rows = sdtm["VS"]
    assert len(rows) == len(raw(study_dirs, "VS"))
    for r in rows:
        assert r["VSPOS"] == ("SITTING" if r["VSTESTCD"] in ("SYSBP", "DIABP", "PULSE") else None)
        assert r["VSSTRESN"] == float(r["VSORRES"]) and r["VSSTRESU"] == r["VSORRESU"]
        assert (r["VISITNUM"], r["VISIT"]) in VISIT.values()
    flagged = [r for r in rows if r["VSLOBXFL"] == "Y"]
    assert {r["VISIT"] for r in flagged} == {"SCREENING"}  # V1 is the last observation before the run-in
    # Every subject exposed (60 randomized + 101-015) has one flag per V1 test (protocol section 3).
    exposed = {u(s) for s in SCREENED} - {u(s) for s in V1_FAILURES}
    assert Counter((r["USUBJID"], r["VSTESTCD"]) for r in flagged) == {
        (s, t): 1 for s in exposed for t in ("SYSBP", "DIABP", "PULSE", "TEMP", "HEIGHT", "WEIGHT")}
    check_seq(rows, "VS")


def test_qs(sdtm, study_dirs):
    rows = sdtm["QS"]
    scores = defaultdict(dict)
    for r in raw(study_dirs, "QS"):
        scores[(raw_usubjid(r), r["VISIT"])][r["QSTESTCD"]] = int(r["QSORRES"])
    items = [r for r in rows if r["QSTESTCD"] != "TNSSTOT"]
    totals = {(r["USUBJID"], r["VISITNUM"]): r for r in rows if r["QSTESTCD"] == "TNSSTOT"}
    assert len(items) == len(raw(study_dirs, "QS"))
    assert len(totals) == len(scores)
    for (key, visit), s in scores.items():
        total = totals[(key, VISIT[visit][0])]
        assert total["QSSTRESN"] == sum(s.values()) == int(total["QSSTRESC"])
        assert total["QSORRES"] is None and total["QSDRVFL"] == "Y"
    for r in rows:
        assert r["QSCAT"] == "TOTAL NASAL SYMPTOM SCORE" and r["QSEVLINT"] == "-PT12H"
        if r["QSTESTCD"] != "TNSSTOT":
            assert r["QSDRVFL"] is None and r["QSSTRESC"] == r["QSORRES"]
    assert {r["VISIT"] for r in rows if r["QSLOBXFL"] == "Y"} == {"SCREENING"}
    check_seq(rows, "QS")


def test_ds(sdtm, study_dirs):
    rows = sdtm["DS"]
    assert len(rows) == len(raw(study_dirs, "DS"))
    assert Counter(r["DSDECOD"] for r in rows) == {  # protocol sections 1, 8 and 11
        "INFORMED CONSENT OBTAINED": 64, "RANDOMIZED": 60, "COMPLETED": 58, "SCREEN FAILURE": 4,
        "ADVERSE EVENT": 1, "WITHDRAWAL BY SUBJECT": 1,
    }
    decod = {(r["USUBJID"], r["DSDECOD"]): r for r in rows}
    assert (u("102-006"), "ADVERSE EVENT") in decod and (u("103-017"), "WITHDRAWAL BY SUBJECT") in decod
    for subject in SCREEN_FAILURES:
        epoch = decod[(u(subject), "SCREEN FAILURE")]["EPOCH"]
        assert epoch == ("RUN-IN" if subject == "101-015" else "SCREENING")
    check_seq(rows, "DS")


def test_ts(sdtm):
    ts = defaultdict(list)
    for r in sdtm["TS"]:
        ts[r["TSPARMCD"]].append(r)
    value = {code: [r["TSVAL"] for r in rs] for code, rs in ts.items()}
    expected = {  # protocol section 1 and section 9
        "TITLE": ["A Phase II, Randomized, Double-Blind, Placebo-Controlled Study of FICT-001 10 mg in Seasonal "
                  "Allergic Rhinitis (fictional study)"],
        "SPONSOR": ["Fictional Sponsor"], "TPHASE": ["PHASE II TRIAL"], "INDIC": ["Seasonal allergic rhinitis"],
        "TRT": ["FICT-001"], "DOSE": ["10"], "DOSU": ["mg"], "DOSFRQ": ["QD"], "ROUTE": ["ORAL"],
        "DOSFRM": ["TABLET"], "TCNTRL": ["PLACEBO"], "TBLIND": ["DOUBLE BLIND"], "RANDOM": ["Y"],
        "RANDQT": ["0.5"], "INTMODEL": ["PARALLEL"], "TTYPE": ["EFFICACY", "SAFETY"], "NARMS": ["2"],
        "PLANSUB": ["60"], "ACTSUB": ["60"], "AGEMIN": ["P18Y"], "AGEMAX": ["P65Y"],
        "FCNTRY": ["ARG", "CHL", "MEX"], "PTRTDUR": ["P4W"], "ADDON": ["N"], "DCUTDTC": ["2025-12-31"],
        "REGID": [None], "SDTIGVER": ["3.4"], "SDTMVER": ["2.0"],
    }
    for code, values in expected.items():
        assert value[code] == values, code
    assert ts["REGID"][0]["TSVALNF"] == "NA"
    assert ts["INDIC"][0]["TSVALCD"] is None  # no SNOMED CT code: expected CORE finding
    dm = sdtm["DM"]
    assert value["SSTDTC"] == [min(r["RFICDTC"] for r in dm)]
    assert value["SENDTC"] == [max(r["RFPENDTC"] for r in dm)]
    assert "2025-03-01" <= value["SSTDTC"][0] and value["SENDTC"][0] <= "2025-12-31"  # study period
    for rs in ts.values():
        assert [r["TSSEQ"] for r in rs] == list(range(1, len(rs) + 1))
