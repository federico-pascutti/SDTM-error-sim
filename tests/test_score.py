"""Scoring rules on small hand-written logs, queries and CORE reports. No CORE run and no generated data."""

import pytest

from sdtm_error_sim import score as s

U = "FICT-RHI-201-101-001"
NAMES = s.sdtm_names()


def entry(domain, variable, stage="raw", layer=1):
    return {"stage": stage, "domain": domain, "variable": variable, "expected_layer": layer, "confidence": "high",
            "description": "test"}


def logged(domain, variable, key, stage="raw", role="seeded", action="MODIFY", old="a", new="b", defect="T01", usubjid=U):
    return {"DEFECT_ID": defect, "STAGE": stage, "USUBJID": usubjid, "DOMAIN": domain, "VARIABLE": variable, "RECORD_KEY": key,
            "ACTION": action, "ORIGINAL_VALUE": old, "SEEDED_VALUE": new, "ROLE": role, "RELATED_USUBJID": ""}


def query(points, rule="EC001", usubjid=U, supporting=""):
    return {"QUERY_ID": "Q1", "RULE_ID": rule, "USUBJID": usubjid, "FORM": points.split(":")[0], "RECORD_KEY": "", "FIELD": "",
            "QUERIED_DATA": points, "SUPPORTING_DATA": supporting, "QUERY_TEXT_EN": ""}


def finding(domain, key, variables, message="", rule="CORE-000001", usubjid=U):
    return s.Finding(rule, message, domain, usubjid, key, tuple(variables))


def run(entries, log, queries=(), seeded=(), clean=(), no_credit=(), domains=None, listings=None):
    catalog = {f"T{n:02d}": e for n, e in enumerate(entries, start=1)}
    matrix, wrong, totals = s.score(catalog, log, list(queries), list(clean), list(seeded), domains or {}, listings or {},
                                    set(no_credit), NAMES)
    return matrix, wrong, totals


# ---------------------------------------------------------------- layer 1
@pytest.mark.parametrize(("points", "usubjid", "layer"), [
    ("AE:1:AESEV:1", U, 1),
    ("AE:1:*:1", U, 1),
    ("AE:1:AESER:1", U, 3),  # another field
    ("AE:2:AESEV:2", U, 3),  # another record
    ("CM:1:AESEV:1", U, 3),  # another form
    ("AE:1:AESEV:1", "FICT-RHI-201-101-002", 3),
])
def test_query_match(points, usubjid, layer):
    matrix, wrong, _ = run([entry("AE", "AESEV")], [logged("AE", "AESEV", "1")], [query(points, usubjid=usubjid)])
    assert matrix[0]["LAYER"] == layer and len(wrong) == (layer == 3)


def test_supporting_data_give_no_credit():
    matrix, _, _ = run([entry("AE", "AESEV")], [logged("AE", "AESEV", "1")], [query("AE:1:AETERM:1", supporting="AE:1:AESEV:1")])
    assert matrix[0]["LAYER"] == 3


@pytest.mark.parametrize(("points", "layer"), [("QS::*:V3", 1), ("QS::*:V4", 3), ("VS::*:V3", 3)])
def test_missing_page(points, layer):
    log = [logged("QS", name, f"V3/{test}", action="DELETE", new="") for test in ("TNSS01", "TNSS02") for name in ("QSTESTCD", "QSDAT")]
    matrix, _, _ = run([entry("QS", "QSTESTCD, QSDAT")], log, [query(points)])
    assert matrix[0]["LAYER"] == layer and matrix[0]["RECORDS_DETECTED"] == (2 if layer == 1 else 0)


@pytest.mark.parametrize("bottle", ["B0001", "B0002"])
def test_changed_record_key_matches_under_both_values(bottle):
    log = [logged("DA", "DAREFID", "V3/DISPAMT/B0001", old="B0001", new="B0002")]
    matrix, _, _ = run([entry("DA", "DAREFID")], log, [query(f"DA:1:DAREFID:V3/DISPAMT/{bottle}")])
    assert matrix[0]["LAYER"] == 1


# ---------------------------------------------------------------- layer 2
SDTM_ENTRY = entry("AE", "AESEQ", "sdtm", 2)
SDTM_LOG = [logged("AE", "AESEQ", "1", "sdtm"), logged("AE", "EPOCH", "1", "sdtm", role="derived"),
            logged("AE", "AESTDY", "2", "sdtm", role="derived")]


@pytest.mark.parametrize(("found", "layer", "strict", "basis"), [
    (finding("AE", "1", ["AESEQ"]), 2, 2, "listed"),
    (finding("AE", "1", ["DOMAIN"], "--SEQ must be a unique number"), 2, 2, "message"),
    (finding("AE", "1", ["EPOCH"]), 2, 3, "derived"),
    (finding("AE", "1", ["AETERM"], "EPOCH is missing"), 2, 3, "derived"),
    (finding("AE", "1", ["AETERM"], "--SEQNUM is wrong"), 3, 3, ""),  # whole names only
    (finding("AE", "2", ["AESTDY"]), 3, 3, ""),  # a consequence on another record
    (finding("AE", "2", ["AESEQ"]), 3, 3, ""),
    (finding("CM", "1", ["AESEQ"]), 3, 3, ""),
    (finding("AE", "1", ["AESEQ"], usubjid="FICT-RHI-201-101-002"), 3, 3, ""),
    (finding("AE", None, ["AESEQ"], usubjid=""), 3, 3, ""),
])
def test_core_match(found, layer, strict, basis):
    matrix, wrong, _ = run([SDTM_ENTRY], SDTM_LOG, seeded=[found])
    assert (matrix[0]["LAYER"], matrix[0]["LAYER_STRICT"], matrix[0]["MATCH_BASIS"]) == (layer, strict, basis)
    assert len(wrong) == (layer == 3)


def test_best_basis_wins():
    seeded = [finding("AE", "1", ["EPOCH"]), finding("AE", "1", [], "--SEQ", "CORE-000002")]
    matrix, _, _ = run([SDTM_ENTRY], SDTM_LOG, seeded=seeded)
    assert matrix[0]["MATCH_BASIS"] == "message" and matrix[0]["LAYER_STRICT"] == 2


def test_the_two_filters_apply_to_credit_and_to_false_positives():
    mine, other = finding("AE", "1", ["AESEQ"]), finding("AE", "9", ["AETERM"])
    for options in ({"clean": [mine, other]}, {"no_credit": ["CORE-000001"]}):
        matrix, wrong, _ = run([SDTM_ENTRY], SDTM_LOG, seeded=[mine, other], **options)
        assert matrix[0]["LAYER"] == 3 and wrong == []


def test_a_new_record_of_a_rule_in_the_baseline_is_new():
    matrix, _, _ = run([SDTM_ENTRY], SDTM_LOG, seeded=[finding("AE", "1", ["AESEQ"])], clean=[finding("AE", "2", ["AESEQ"])])
    assert matrix[0]["LAYER"] == 2


def test_changed_usubjid_is_found_under_the_new_and_filtered_under_the_clean_value():
    new = "FICT-RHI-201-103-099"
    log = [logged("AE", "USUBJID", "1", "sdtm", old=U, new=new)]
    found = finding("AE", "1", ["USUBJID"], usubjid=new)
    assert run([entry("AE", "USUBJID", "sdtm", 2)], log, seeded=[found])[0][0]["LAYER"] == 2
    assert run([entry("AE", "USUBJID", "sdtm", 2)], log, seeded=[found], clean=[finding("AE", "1", ["X"])])[0][0]["LAYER"] == 3


def test_raw_defect_is_found_under_its_sdtm_names():
    log = [logged("VS", "VSORRES", "V3/SYSBP")]
    matrix, _, _ = run([entry("VS", "VSORRES")], log, seeded=[finding("VS", "WEEK 2/SYSBP", ["VSSTRESN"])])
    assert matrix[0]["LAYER"] == 2
    ex = [{"USUBJID": U, "EXSTDTC": "2025-09-19", "EXTRT": "PLACEBO", "EXENDTC": "2025-09-30"},
          {"USUBJID": U, "EXSTDTC": "2025-09-12", "EXTRT": "PLACEBO", "EXENDTC": "2025-09-18"}]
    log = [logged("EX", "EXENDAT", "ET", old="25-SEP-2025", new="30-SEP-2025")]
    for key, layer in (("2025-09-19/PLACEBO", 2), ("2025-09-12/PLACEBO", 3)):
        matrix, _, _ = run([entry("EX", "EXENDAT")], log, seeded=[finding("EX", key, ["EXENDTC"])], domains={"EX": ex})
        assert matrix[0]["LAYER"] == layer


def test_first_layer_wins():
    log = [logged("AE", "AESEV", "1")]
    matrix, wrong, _ = run([entry("AE", "AESEV")], log, [query("AE:1:AESEV:1")], [finding("AE", "1", ["AESEV"])])
    assert (matrix[0]["LAYER"], matrix[0]["MATCH_BASIS"], matrix[0]["RULES"]) == (1, "", "EC001") and wrong == []


# ---------------------------------------------------------------- outputs
def test_summary_counts_both_ways():
    entries = [SDTM_ENTRY, entry("AE", "AESEV", "sdtm", 2)]
    log = SDTM_LOG + [logged("AE", "AESEV", "5", "sdtm", defect="T02")]
    seeded = [finding("AE", "1", ["EPOCH"]), finding("AE", "5", ["AESEV"])]
    _, _, totals = run(entries, log, seeded=seeded)
    counts = {r["ITEM"]: (r["STRICT"], r["INCLUSIVE"]) for r in totals}
    assert counts["layer 2 (CORE finding)"] == (1, 2) and counts["reached layer 3"] == (1, 0)
    assert counts["expected layer was right"] == (1, 2) and counts["total"] == (2, 2)


def test_false_positive_columns():
    seeded = [finding("AE", "1", ["AESEQ"]), finding("AE", "9", ["AESEQ"]),
              finding("AE", "9", ["AETERM"], rule="CORE-000002", usubjid="FICT-RHI-201-101-002")]
    _, wrong, totals = run([SDTM_ENTRY], SDTM_LOG, seeded=seeded)
    assert [(r["RULE_ID"], r["SAME_RULE_AS_MATCHED_DETECTION"], r["SUBJECT_HAS_DEFECT"]) for r in wrong] == [
        ("CORE-000001", "yes", "yes"), ("CORE-000002", "no", "no")]
    assert {"SECTION": "false positives", "ITEM": "CORE: total", "STRICT": 2, "INCLUSIVE": 2} in totals


def test_in_listing_only_for_layer_3():
    listings = {"RL001": [], "RL002": [], "RL003": [{"USUBJID": U, "AESPID": "1"}],
                "RL004": [{"USUBJID": U, "AESPID": "2", "MHSPID": "1"}]}
    assert run([SDTM_ENTRY], SDTM_LOG, listings=listings)[0][0]["IN_LISTING"] == "RL003"
    derived = run([SDTM_ENTRY], SDTM_LOG, seeded=[finding("AE", "1", ["EPOCH"])], listings=listings)[0][0]
    assert derived["IN_LISTING"] == "RL003"  # layer 3 in the strict count
    assert run([SDTM_ENTRY], SDTM_LOG, seeded=[finding("AE", "1", ["AESEQ"])], listings=listings)[0][0]["IN_LISTING"] == ""
    assert run([entry("DM", "SEX", "sdtm")], [logged("DM", "SEX", "", "sdtm")], listings=listings)[0][0]["IN_LISTING"] == "none"


def test_catalog_entry_without_a_log_row_stops():
    with pytest.raises(ValueError, match="T01"):
        run([SDTM_ENTRY], [])


def test_core_report_is_read_by_row():
    domains = {"VS": [{"USUBJID": U, "VISIT": "WEEK 2", "VSTESTCD": "SYSBP"}]}
    issue = {"core_id": "CORE-000001", "message": "m", "dataset": "VS", "USUBJID": U, "row": 1, "SEQ": 1, "variables": ["VSDY"]}
    whole = issue | {"USUBJID": "", "row": "", "SEQ": ""}
    assert [f.key for f in s.read_core({"Issue_Details": [issue, whole]}, domains)] == ["WEEK 2/SYSBP", None]
    with pytest.raises(ValueError, match="is not of"):
        s.read_core({"Issue_Details": [issue | {"USUBJID": "other"}]}, domains)


def test_rules_marked_no_are_read_from_the_document():
    no_credit = s.rules_without_credit()
    assert {"CORE-000110", "CORE-000510", "CORE-002056"} <= no_credit
    assert not {"CORE-000701", "CORE-000516", "CORE-000927"} & no_credit


def test_names_come_from_the_mapping_spec():
    assert NAMES["EX", "EXENDAT"] == {"EXENDTC"} and NAMES["VS", "VSORRES"] == {"VSORRES", "VSSTRESC", "VSSTRESN"}
