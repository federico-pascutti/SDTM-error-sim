"""The review listings select the records that the DVP describes. Expected limits are written by hand."""

import pytest

from sdtm_error_sim.edit_checks import load_dvp
from sdtm_error_sim.review_listings import LISTINGS, make_listings, read_sdtm

S1, S2 = "FICT-RHI-201-101-001", "FICT-RHI-201-101-002"


def vs(test, value, visit="SCREENING", day="2025-03-31", subject=S1):
    return {"USUBJID": subject, "VISIT": visit, "VSDTC": day, "VSTESTCD": test, "VSSTRESN": value, "VSSTRESU": "mmHg"}


def cm(start, end, number="1", subject=S1):
    names = ("CMTRT", "CMINDC", "CMDOSE", "CMDOSTXT", "CMDOSU", "CMDOSFRQ", "CMROUTE", "CMENRTPT")
    return dict.fromkeys(names) | {"USUBJID": subject, "CMSPID": number, "CMSTDTC": start, "CMENDTC": end}


def study(**domains):
    return {"DM": [{"USUBJID": S1, "RFPENDTC": "2025-05-20"}], "VS": [], "CM": [], "AE": [], "MH": []} | domains


@pytest.mark.parametrize(
    "test, value, listed",
    [
        ("SYSBP", 180, True), ("SYSBP", 179, False), ("SYSBP", 90, False), ("SYSBP", 89, True),
        ("DIABP", 120, True), ("DIABP", 119, False), ("DIABP", 60, False), ("DIABP", 59, True),
        ("PULSE", 200, False), ("SYSBP", None, False),
    ],
)
def test_rl001_limits(test, value, listed):
    assert len(make_listings(study(VS=[vs(test, value)]))["RL001"]) == listed


# V1 on 31-MAR-2025, so the period opens on 28-FEB-2025; V4 on 05-MAY-2025.
@pytest.mark.parametrize(
    "start, end, listed",
    [
        ("2025-01-10", "2025-02-28", True), ("2025-01-10", "2025-02-27", False),
        ("2025-05-05", "2025-05-06", True), ("2025-05-06", "2025-05-07", False),
        ("2025-01-10", None, True),  # ongoing
        ("2020", "2025-02", True), ("2020", "2025-01", False),  # partial dates that could, or could not, fall inside
        ("2025-05", None, True), ("2025-06", None, False),
    ],
)
def test_rl002_period(start, end, listed):
    visits = [vs("SYSBP", 120), vs("SYSBP", 120, "WEEK 4", "2025-05-05")]
    assert len(make_listings(study(VS=visits, CM=[cm(start, end)]))["RL002"]) == listed


def test_rl002_screen_failure_uses_end_of_participation():
    rows = make_listings(study(VS=[vs("SYSBP", 120)], CM=[cm("2025-05-20", None), cm("2025-05-21", None, "2")]))["RL002"]
    assert [(r["CMSPID"], r["LAST_VISIT_DATE"]) for r in rows] == [("1", "2025-05-20")]


def test_rl003_lists_every_event_with_its_coded_term(sdtm):
    rows = make_listings(sdtm)["RL003"]
    assert len(rows) == len(sdtm["AE"]) > 0
    assert all(r["AETERM"] and r["AEDECOD"].startswith("FAKE ") for r in rows)


def test_rl004_pairs_terms_of_the_same_subject():
    mh = [{"USUBJID": s, "MHSPID": n, "MHTERM": t, "MHSTDTC": "2020", "MHENDTC": None}
          for s, n, t in [(S1, "1", "gastritis"), (S1, "2", "miopia"), (S2, "1", "neumonia")]]
    ae = [dict.fromkeys(("AEDECOD", "AESEV", "AESER", "AEREL", "AEENDTC"))
          | {"USUBJID": S1, "AESPID": "1", "AETERM": "cefalea", "AESTDTC": "2025-04-01"}]
    rows = make_listings(study(MH=mh, AE=ae))["RL004"]
    assert [(r["USUBJID"], r["MHTERM"], r["AETERM"]) for r in rows] == [
        (S1, "gastritis", "cefalea"), (S1, "miopia", "cefalea")]


def test_every_listing_rule_is_written(study_dirs):
    assert set(LISTINGS) == {rule_id for rule_id, rule in load_dvp().items() if rule["action"] == "listing"}
    assert set(make_listings(read_sdtm(study_dirs["out"]))) == set(LISTINGS)
