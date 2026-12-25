"""The site makes the queried data equal to the clean raw data and changes nothing else."""

import pytest
from test_edit_checks import add, change, drop, edited

from sdtm_error_sim.edit_checks import read_raw, run_checks
from sdtm_error_sim.site_responses import answer

VS = {"SITEID": "101", "SUBJID": "001", "VISIT": "V2"}


@pytest.fixture(scope="session")
def clean(study_dirs):
    return read_raw(study_dirs["raw"])


def respond(clean, *edits):
    raw = edited(clean, *edits)
    log, audit, after = answer(raw, clean, run_checks(raw)[0])
    assert all(q["STATUS"] == "CLOSED" for q in log)
    return raw, log, audit, after


def test_clean_study_does_not_change(clean):
    _, log, audit, after = respond(clean)
    assert log == [] and audit == [] and after == clean


def test_value_is_restored(clean):
    original = next(r for r in clean["VS"] if r["VSTESTCD"] == "SYSBP" and r.items() >= VS.items())["VSORRES"]
    _, [query], [row], after = respond(clean, change("VS", VS | {"VSTESTCD": "SYSBP"}, VSORRES="1300"))
    assert after == clean
    assert (row["ACTION"], row["FIELD"], row["OLD_VALUE"], row["NEW_VALUE"]) == ("MODIFY", "VSORRES", "1300", original)
    assert row["RECORD_KEY"] == "V2/SYSBP" and row["QUERY_IDS"] == query["QUERY_ID"]
    assert row["CHANGED_BY"] == "Site 101 study coordinator" and row["CHANGED_DATE"] == "08-JAN-2026"
    assert row["REASON"]


def test_extra_record_is_deleted(clean):
    _, _, audit, after = respond(clean, add("VS", VS | {"VSTESTCD": "PULSE"}, VSORRES="71.5"))
    assert after == clean
    assert {row["ACTION"] for row in audit} == {"DELETE"}
    assert {row["FIELD"]: row["OLD_VALUE"] for row in audit}["VSORRES"] == "71.5"
    assert len(audit) == len(clean["VS"][0])  # one row per field
    assert all(row["NEW_VALUE"] == "" for row in audit)


def test_missing_page_is_entered(clean):
    page = [r for r in clean["QS"] if r["SITEID"] == "101" and r["SUBJID"] == "001" and r["VISIT"] == "V3"]
    _, _, audit, after = respond(clean, drop("QS", SITEID="101", SUBJID="001", VISIT="V3"))
    assert after == clean  # also in the same order
    assert {row["ACTION"] for row in audit} == {"INSERT"}
    assert len(audit) == len(page) * len(page[0])


def test_missing_disposition_is_entered(clean):
    _, _, _, after = respond(clean, drop("DS", SITEID="101", SUBJID="001", DSDECOD="COMPLETED"))
    assert after == clean


def test_wrong_visit_is_restored_and_not_deleted(clean):
    _, _, audit, after = respond(clean, change("VS", VS | {"VSTESTCD": "PULSE"}, VISIT="V3"))
    assert after == clean
    assert [(row["ACTION"], row["FIELD"], row["OLD_VALUE"], row["NEW_VALUE"]) for row in audit] == [
        ("MODIFY", "VISIT", "V3", "V2")]


def test_true_value_is_confirmed(clean):
    """The query is right to ask, but the source document has the same value."""
    source = edited(clean, change("VS", VS | {"VSTESTCD": "SYSBP"}, VSORRES="1300"))
    log, audit, after = answer(source, source, run_checks(source)[0])
    assert [q["RESPONSE_EN"] for q in log] == ["Checked against the source document. Confirmed, no change."]
    assert audit == [] and after == source


def test_two_queries_on_one_error_give_one_change(clean):
    _, log, audit, after = respond(clean, change("VS", VS | {"VSTESTCD": "DIABP"}, VSORRES="390"))
    assert [q["RULE_ID"] for q in log] == ["EC020", "EC021"]
    assert {q["RESPONSE_EN"] for q in log} == {"Checked against the source document and corrected."}
    assert [row["QUERY_IDS"] for row in audit] == ["Q00001; Q00002"]
    assert after == clean


def test_error_that_no_query_asked_about_stays(clean):
    pulse = VS | {"VSTESTCD": "PULSE"}
    raw, log, audit, after = respond(clean, change("VS", pulse, VSORRES="66.6", VSORRESU="kg"))
    assert [q["RULE_ID"] for q in log] == ["EC013"]
    assert [row["FIELD"] for row in audit] == ["VSORRESU"]
    [record] = [r for r in after["VS"] if r.items() >= pulse.items()]
    assert record["VSORRES"] == "66.6" and record["VSORRESU"] == "beats/min"
