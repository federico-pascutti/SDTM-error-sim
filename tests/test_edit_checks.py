"""Every edit check has a value that fires and boundary or in-range values that do not.

Expected limits are written by hand from study/protocol_summary.md and reference/thresholds.md. The subjects are those whose
role protocol section 11 fixes: 101-001 completes the study, 101-004 and 101-015 are screen failures, 102-006 stops for an
adverse event and 103-017 withdraws.
"""

import re
from pathlib import Path

import pytest

from sdtm_error_sim.edit_checks import FORMS, load_dvp, read_points, read_raw, run_checks

COMPLETER, STOPPED_AE, WITHDREW = ("101", "001"), ("102", "006"), ("103", "017")
FAILED_V1, FAILED_V2 = ("101", "004"), ("101", "015")
MODULES = Path(__file__).resolve().parents[1] / "src" / "sdtm_error_sim"


# ---------------------------------------------------------------- small changes to a copy of the clean raw data
def matches(row, where):
    return all(row[name] == value for name, value in where.items())


def change(form, where, **values):
    """Set fields on every record that matches."""

    def apply(raw):
        found = [row for row in raw[form] if matches(row, where)]
        assert found, (form, where)
        for row in found:
            row.update(values)

    return apply


def drop(form, **where):
    def apply(raw):
        kept = [row for row in raw[form] if not matches(row, where)]
        assert len(kept) < len(raw[form]), (form, where)
        raw[form][:] = kept

    return apply


def add(form, where, **values):
    """Add a copy of the first record that matches, with some fields changed."""

    def apply(raw):
        raw[form].append(next(row for row in raw[form] if matches(row, where)) | values)

    return apply


def edited(raw, *edits, subject=None):
    """A changed copy of the raw data, for one subject (site, number) or for the whole study."""
    copy = {
        form: [dict(row) for row in raw[form] if subject is None or (row["SITEID"], row["SUBJID"]) == subject]
        for form in FORMS
    }
    for edit in edits:
        edit(copy)
    return copy


# ---------------------------------------------------------------- cases
AE = {
    "STUDYID": "FICT-RHI-201", "SITEID": "101", "SUBJID": "001", "AESPID": "1", "AETERM": "cefalea", "AESTDAT": "15-SEP-2025",
    "AEONGO": "N", "AEENDAT": "16-SEP-2025", "AESEV": "MILD", "AESER": "N", "AESDTH": "", "AESLIFE": "", "AESHOSP": "",
    "AESDISAB": "", "AESCONG": "", "AESMIE": "", "AEREL": "NOT RELATED", "AEACN": "DOSE NOT CHANGED",
    "AEOUT": "RECOVERED/RESOLVED",
}
NOT_SERIOUS = dict.fromkeys(("AESDTH", "AESLIFE", "AESHOSP", "AESDISAB", "AESCONG", "AESMIE"), "N")


def events(*changes):
    """Replace the adverse events of 101-001 with the event above, once per set of changes."""

    def apply(raw):
        raw["AE"][:] = [AE | values for values in changes]

    return apply


def event(**values):
    return events(values)


def ds(event_name, day):
    return change("DS", {"DSDECOD": event_name}, DSSTDAT=day)


def vital(test, value, visit="V2"):
    return change("VS", {"VISIT": visit, "VSTESTCD": test}, VSORRES=value)


def page(form, visit, day):
    return change(form, {"VISIT": visit}, **{{"VS": "VSDAT", "QS": "QSDAT", "DA": "DADAT", "IE": "IEDAT"}[form]: day})


def scores(visit, *values):
    return [change("QS", {"VISIT": visit, "QSTESTCD": f"TNSS0{n}"}, QSORRES=v) for n, v in enumerate(values, start=1)]


def run_in(dispensed, returned, v1="01-SEP-2025", v2="11-SEP-2025"):
    return [
        page("DA", "V1", v1), page("DA", "V2", v2), change("DA", {"VISIT": "V1", "DATESTCD": "DISPAMT"}, DAORRES=dispensed),
        change("DA", {"VISIT": "V2", "DATESTCD": "RETAMT"}, DAORRES=returned),
    ]


CONSENT, RANDOMIZED = "INFORMED CONSENT OBTAINED", "RANDOMIZED"
DAY1 = ds(RANDOMIZED, "10-SEP-2025")  # then day 12 = 21-SEP, day 18 = 27-SEP, day 26 = 05-OCT, day 32 = 11-OCT
CONSENTED = ds(CONSENT, "03-SEP-2025")
MH1 = {"MHSPID": "1"}

# rule, subject, edits, number of queries expected from that rule
CASES = [
    ("EC001", COMPLETER, [change("DM", {}, SEX="")], 1),
    ("EC001", COMPLETER, [change("VS", {"VISIT": "V2"}, VSDAT="")], 1),  # one page date, one query
    ("EC001", COMPLETER, [change("VS", {"VISIT": "V2", "VSTESTCD": "PULSE"}, VSORRES=" ")], 1),
    ("EC001", COMPLETER, [event(AEONGO="Y", AEENDAT="")], 0),  # conditional field
    ("EC002", COMPLETER, [event(AESER="Y", **NOT_SERIOUS | {"AESHOSP": "Y"})], 0),
    ("EC002", COMPLETER, [event(AESER="Y", **NOT_SERIOUS | {"AESHOSP": "Y", "AESMIE": ""})], 1),
    ("EC002", COMPLETER, [event(AESER="Y")], 6),
    ("EC002", COMPLETER, [event(AESER="N")], 0),
    ("EC003", COMPLETER, [event(AEENDAT="")], 1),
    ("EC003", COMPLETER, [event(AEONGO="Y", AEENDAT="")], 0),
    ("EC003", COMPLETER, [event()], 0),
    ("EC003", COMPLETER, [change("MH", MH1, MHONGO="N", MHENDAT="")], 1),
    ("EC004", FAILED_V1, [change("IE", {}, IETESTCD="")], 1),
    ("EC004", FAILED_V1, [], 0),
    ("EC005", COMPLETER, [drop("VS", VISIT="V3")], 1),
    ("EC005", COMPLETER, [drop("QS", VISIT="V2"), drop("DA", VISIT="V4")], 2),
    ("EC005", COMPLETER, [drop("VS", VISIT="V3", VSTESTCD="PULSE")], 0),  # the page still exists
    ("EC005", COMPLETER, [drop("VS", VISIT="V1")], 0),  # the rule covers V2, V3 and V4
    ("EC005", STOPPED_AE, [], 0),
    ("EC005", STOPPED_AE, [DAY1, ds("ADVERSE EVENT", "27-SEP-2025")], 0),  # day 18, last day of the V3 window
    ("EC005", STOPPED_AE, [DAY1, ds("ADVERSE EVENT", "28-SEP-2025")], 3),  # day 19: VS, QS and DA of V3
    ("EC005", WITHDREW, [ds(RANDOMIZED, "10-APR-2025"), ds("WITHDRAWAL BY SUBJECT", "11-MAY-2025")], 0),  # day 32
    ("EC005", WITHDREW, [ds(RANDOMIZED, "10-APR-2025"), ds("WITHDRAWAL BY SUBJECT", "12-MAY-2025")], 3),  # day 33
    ("EC006", COMPLETER, [drop("DS", DSDECOD=CONSENT)], 1),
    ("EC006", COMPLETER, [drop("DS", DSDECOD="COMPLETED")], 1),
    ("EC006", WITHDREW, [], 0),
    ("EC006", FAILED_V1, [], 0),  # not randomized: no end-of-study record needed
    ("EC010", COMPLETER, [change("DM", {}, SEX="X")], 1),
    ("EC010", COMPLETER, [change("QS", {"VISIT": "V3", "QSTESTCD": "TNSS01"}, QSORRES="4")], 1),
    ("EC010", COMPLETER, scores("V3", "0", "3", "0", "3"), 0),
    ("EC010", COMPLETER, [event(AESEV="mild")], 1),
    ("EC011", COMPLETER, [event(AESTDAT="31-SEP-2025")], 1),
    ("EC011", COMPLETER, [event(AESTDAT="30-SEP-2025", AEENDAT="30-SEP-2025")], 0),
    ("EC011", COMPLETER, [event(AESTDAT="UN-SEP-2025")], 0),  # partial allowed
    ("EC011", COMPLETER, [change("DM", {}, BRTHDAT="UN-MAR-1990")], 1),  # partial not allowed
    ("EC011", COMPLETER, [change("DM", {}, BRTHDAT="1990-03-05")], 1),
    ("EC012", COMPLETER, [vital("TEMP", "36,5")], 1),
    ("EC012", COMPLETER, [vital("TEMP", "36.5")], 0),
    ("EC012", COMPLETER, [change("DA", {"VISIT": "V3", "DATESTCD": "RETAMT"}, DAORRES="0")], 0),
    ("EC012", COMPLETER, [change("DA", {"VISIT": "V3", "DATESTCD": "RETAMT"}, DAORRES="-1")], 1),
    ("EC012", COMPLETER, [change("DA", {"VISIT": "V3", "DATESTCD": "RETAMT"}, DAORRES="1.5")], 1),
    ("EC013", COMPLETER, [change("VS", {"VISIT": "V1", "VSTESTCD": "WEIGHT"}, VSORRESU="cm")], 1),
    ("EC013", COMPLETER, [change("VS", {"VISIT": "V1", "VSTESTCD": "WEIGHT"}, VSORRESU="kg")], 0),
    ("EC020", COMPLETER, [vital("SYSBP", "49")], 1),
    ("EC020", COMPLETER, [vital("SYSBP", "50")], 0),
    ("EC020", COMPLETER, [vital("SYSBP", "400")], 0),
    ("EC020", COMPLETER, [vital("SYSBP", "401")], 1),
    ("EC020", COMPLETER, [vital("DIABP", "24")], 1),
    ("EC020", COMPLETER, [vital("DIABP", "25")], 0),
    ("EC020", COMPLETER, [vital("DIABP", "370")], 0),
    ("EC020", COMPLETER, [vital("DIABP", "371")], 1),
    ("EC020", COMPLETER, [vital("PULSE", "9")], 1),
    ("EC020", COMPLETER, [vital("PULSE", "10")], 0),
    ("EC020", COMPLETER, [vital("PULSE", "600")], 0),
    ("EC020", COMPLETER, [vital("PULSE", "601")], 1),
    ("EC020", COMPLETER, [vital("TEMP", "9.9")], 1),
    ("EC020", COMPLETER, [vital("TEMP", "10")], 0),
    ("EC020", COMPLETER, [vital("TEMP", "50.0")], 0),
    ("EC020", COMPLETER, [vital("TEMP", "50.1")], 1),
    ("EC020", COMPLETER, [vital("HEIGHT", "17", "V1")], 0),  # no published limit for height
    ("EC021", COMPLETER, [vital("SYSBP", "120"), vital("DIABP", "120")], 1),
    ("EC021", COMPLETER, [vital("SYSBP", "120"), vital("DIABP", "119")], 0),
    ("EC022", COMPLETER, [change("DA", {"VISIT": "V3", "DATESTCD": "RETAMT"}, DAORRES="29")], 1),
    ("EC022", COMPLETER, [change("DA", {"VISIT": "V3", "DATESTCD": "RETAMT"}, DAORRES="28")], 0),
    ("EC030", COMPLETER, [page("VS", "V1", "31-AUG-2025")], 1),
    ("EC030", COMPLETER, [page("VS", "V1", "01-SEP-2025")], 0),
    ("EC030", COMPLETER, [page("VS", "V4", "31-DEC-2025")], 0),
    ("EC030", COMPLETER, [page("VS", "V4", "01-JAN-2026")], 1),
    ("EC030", WITHDREW, [page("QS", "V1", "28-FEB-2025")], 1),
    ("EC030", WITHDREW, [page("QS", "V1", "01-MAR-2025")], 0),
    ("EC030", WITHDREW, [change("EX", {"VISIT": "ET"}, EXENDAT="31-MAY-2025")], 0),
    ("EC030", WITHDREW, [change("EX", {"VISIT": "ET"}, EXENDAT="01-JUN-2025")], 1),
    ("EC031", COMPLETER, [event(AEENDAT="14-SEP-2025")], 1),
    ("EC031", COMPLETER, [event(AEENDAT="15-SEP-2025")], 0),
    ("EC031", COMPLETER, [event(AEENDAT="UN-AUG-2025")], 0),  # only complete dates are compared
    ("EC031", COMPLETER, [change("EX", {"VISIT": "V3"}, EXSTDAT="20-SEP-2025", EXENDAT="19-SEP-2025")], 1),
    ("EC032", COMPLETER, [CONSENTED, event(AESTDAT="02-SEP-2025")], 1),
    ("EC032", COMPLETER, [CONSENTED, event(AESTDAT="03-SEP-2025")], 0),
    ("EC032", COMPLETER, [CONSENTED, event(AESTDAT="UN-AUG-2025")], 0),
    ("EC033", COMPLETER, [CONSENTED, change("MH", MH1, MHSTDAT="04-SEP-2025")], 1),
    ("EC033", COMPLETER, [CONSENTED, change("MH", MH1, MHSTDAT="03-SEP-2025")], 0),
    ("EC033", COMPLETER, [CONSENTED, change("MH", MH1, MHSTDAT="UN-OCT-2025")], 0),
    ("EC035", COMPLETER, [CONSENTED, *[page(f, "V1", "03-SEP-2025") for f in ("VS", "QS", "DA", "IE")]], 0),
    ("EC035", COMPLETER, [CONSENTED, *[page(f, "V1", "03-SEP-2025") for f in ("VS", "DA", "IE")],
                          page("QS", "V1", "02-SEP-2025")], 1),
    ("EC040", COMPLETER, [CONSENTED, change("DM", {}, BRTHDAT="03-SEP-2007")], 0),  # 18 on the day of consent
    ("EC040", COMPLETER, [CONSENTED, change("DM", {}, BRTHDAT="04-SEP-2007")], 1),  # 17
    ("EC040", COMPLETER, [CONSENTED, change("DM", {}, BRTHDAT="04-SEP-1959")], 0),  # 65
    ("EC040", COMPLETER, [CONSENTED, change("DM", {}, BRTHDAT="03-SEP-1959")], 1),  # 66
    ("EC040", COMPLETER, [CONSENTED, change("DM", {}, BRTHDAT="04-SEP-2025")], 1),  # born after consent
    ("EC040", FAILED_V1, [change("DM", {}, BRTHDAT="01-JAN-2015")], 0),  # not randomized
    ("EC041", COMPLETER, scores("V1", "2", "2", "1", "1"), 1),
    ("EC041", COMPLETER, scores("V1", "2", "2", "2", "0"), 0),
    ("EC041", COMPLETER, scores("V2", "3", "1", "3", "0"), 1),
    ("EC041", COMPLETER, scores("V3", "0", "0", "0", "0"), 0),
    ("EC041", FAILED_V2, [], 0),  # fails I5 at V2 and is not randomized
    ("EC042", COMPLETER, run_in("14", "6"), 0),  # 8 tablets in 10 days = 80 %
    ("EC042", COMPLETER, run_in("14", "7"), 1),  # 7 tablets in 10 days = 70 %
    ("EC042", COMPLETER, run_in("14", "7", v2="10-SEP-2025"), 1),  # 7 tablets in 9 days = 77.8 %
    ("EC043", COMPLETER, [change("IE", {"VISIT": "V2"}, IEYN="N")], 1),
    ("EC043", COMPLETER, [], 0),
    ("EC043", FAILED_V2, [change("IE", {"VISIT": "V2"}, IEYN="Y")], 1),
    ("EC043", FAILED_V2, [], 0),  # V1 = Y and V2 = N is consistent
    ("EC044", FAILED_V2, [add("VS", {"VISIT": "V2"}, VISIT="V3")], 1),
    ("EC044", FAILED_V2, [add("EX", {"VISIT": "V2"}, VISIT="ET")], 1),
    ("EC044", FAILED_V2, [], 0),  # it has data at V2 and a run-in EX record
    ("EC050", COMPLETER, [event(AESER="Y", **NOT_SERIOUS)], 1),
    ("EC050", COMPLETER, [event(AESER="Y", **NOT_SERIOUS | {"AESMIE": "Y"})], 0),
    ("EC050", COMPLETER, [event(AESER="N", AESHOSP="Y")], 1),
    ("EC050", COMPLETER, [event(AESER="N", **NOT_SERIOUS)], 0),
    ("EC051", COMPLETER, [event(AEOUT="FATAL")], 1),
    ("EC051", COMPLETER, [event(AESDTH="Y")], 1),
    ("EC051", COMPLETER, [event(AEOUT="FATAL", AESDTH="Y")], 0),
    ("EC052", COMPLETER, [event(AEONGO="Y", AEOUT="UNKNOWN")], 1),  # the end date is filled
    ("EC052", COMPLETER, [event(AEONGO="Y", AEENDAT="")], 1),  # ongoing and recovered
    ("EC052", COMPLETER, [event(AEONGO="Y", AEENDAT="", AEOUT="RECOVERED/RESOLVED WITH SEQUELAE")], 1),
    ("EC052", COMPLETER, [event(AEONGO="Y", AEENDAT="", AEOUT="RECOVERING/RESOLVING")], 0),
    ("EC053", COMPLETER, [event(AEACN="DRUG WITHDRAWN")], 1),
    ("EC053", COMPLETER, [event(AEACN="DRUG INTERRUPTED")], 0),
    ("EC053", STOPPED_AE, [change("AE", {"AEACN": "DRUG WITHDRAWN"}, AEACN="DOSE NOT CHANGED")], 1),
    ("EC053", STOPPED_AE, [], 0),
    ("EC060", COMPLETER, [add("VS", {"VISIT": "V1", "VSTESTCD": "WEIGHT"}, VISIT="V3")], 1),
    ("EC060", COMPLETER, [], 0),  # height and weight at V1
    ("EC061", COMPLETER, [add("DM", {})], 1),
    ("EC061", COMPLETER, [add("DM", {}, SUBJID="002")], 0),
    ("EC062", COMPLETER, [add("VS", {"VISIT": "V2", "VSTESTCD": "PULSE"}, VSORRES="70")], 1),
    ("EC062", COMPLETER, [add("DA", {"VISIT": "V2", "DATESTCD": "DISPAMT"}, DAREFID="B9999")], 0),  # another bottle
    ("EC062", COMPLETER, [add("DA", {"VISIT": "V2", "DATESTCD": "DISPAMT"})], 1),
    ("EC063", COMPLETER, [events({}, {"AESPID": "2", "AETERM": "Cefalea "})], 1),
    ("EC063", COMPLETER, [events({}, {"AESPID": "2", "AESTDAT": "16-SEP-2025"})], 0),
    ("EC063", COMPLETER, [events({}, {"AESPID": "2", "AETERM": "mareo"})], 0),
]
# EC034: with Day 1 on 10-SEP-2025, the first and last day of each window and the days just outside.
CASES += [
    ("EC034", COMPLETER, [DAY1, *[page(f, v, d) for f in ("VS", "QS", "DA", "IE") for v, d in dates.items()
                                  if f != "IE" or v == "V1"]], fires)
    for dates, fires in [
        ({"V1": "01-SEP-2025", "V3": "21-SEP-2025", "V4": "05-OCT-2025"}, 0),  # days -9, 12, 26
        ({"V1": "05-SEP-2025", "V3": "27-SEP-2025", "V4": "11-OCT-2025"}, 0),  # days -5, 18, 32
        ({"V1": "31-AUG-2025", "V3": "21-SEP-2025", "V4": "05-OCT-2025"}, 4),  # day -10 on four forms
        ({"V1": "06-SEP-2025", "V3": "21-SEP-2025", "V4": "05-OCT-2025"}, 4),  # day -4
        ({"V1": "01-SEP-2025", "V3": "20-SEP-2025", "V4": "05-OCT-2025"}, 3),  # day 11
        ({"V1": "01-SEP-2025", "V3": "28-SEP-2025", "V4": "05-OCT-2025"}, 3),  # day 19
        ({"V1": "01-SEP-2025", "V3": "21-SEP-2025", "V4": "04-OCT-2025"}, 3),  # day 25
        ({"V1": "01-SEP-2025", "V3": "21-SEP-2025", "V4": "12-OCT-2025"}, 3),  # day 33
    ]
]
# EC036: run-in, V3 and V4 intervals (start, end) with Day 1 on 10-SEP-2025.
CASES += [
    ("EC036", COMPLETER, [DAY1, *[change("EX", {"VISIT": v}, EXSTDAT=f"{s}-2025", EXENDAT=f"{e}-2025")
                                  for v, (s, e) in zip(("V2", "V3", "V4"), intervals)]], fires)
    for intervals, fires in [
        ([("03-SEP", "09-SEP"), ("10-SEP", "23-SEP"), ("24-SEP", "07-OCT")], 0),
        ([("03-SEP", "09-SEP"), ("11-SEP", "23-SEP"), ("24-SEP", "07-OCT")], 1),  # starts one day after V2
        ([("03-SEP", "10-SEP"), ("10-SEP", "23-SEP"), ("24-SEP", "07-OCT")], 1),  # the intervals share a day
        ([("03-SEP", "09-SEP"), ("10-SEP", "24-SEP"), ("24-SEP", "07-OCT")], 1),
    ]
]


@pytest.fixture(scope="session")
def clean(study_dirs):
    return read_raw(study_dirs["raw"])


def queries_of(rule_id, raw):
    return [q for q in run_checks(raw)[0] if q["RULE_ID"] == rule_id]


@pytest.mark.parametrize("rule_id, subject, edits, expected", CASES, ids=[f"{c[0]}-{n}" for n, c in enumerate(CASES)])
def test_rule(clean, rule_id, subject, edits, expected):
    assert len(queries_of(rule_id, edited(clean, *edits, subject=subject))) == expected


def test_every_rule_has_a_case_that_fires_and_one_that_does_not():
    rules = {rule_id for rule_id, rule in load_dvp().items() if rule["action"] == "query"}
    assert {c[0] for c in CASES if c[3]} == rules
    assert {c[0] for c in CASES if not c[3]} == rules


def test_clean_study_opens_no_query(clean):
    queries, summary = run_checks(clean)
    assert queries == []
    assert len(summary) == 33


def test_window_rules_need_the_randomized_record(clean):
    raw = edited(clean, drop("DS", DSDECOD="RANDOMIZED"), page("VS", "V3", "30-DEC-2025"), subject=COMPLETER)
    queries, summary = run_checks(raw)
    assert not {"EC005", "EC034", "EC036"} & {q["RULE_ID"] for q in queries}
    without = {row["RULE_ID"]: row["SUBJECTS_WITHOUT_DAY1"] for row in summary}
    assert without["EC005"] == without["EC034"] == without["EC036"] == "1"


def test_ex_dates_do_not_move_day_1(clean):
    raw = edited(clean, change("EX", {"VISIT": "V3"}, EXSTDAT="12-DEC-2025", EXENDAT="13-DEC-2025"), subject=COMPLETER)
    assert queries_of("EC034", raw) == []
    assert len(queries_of("EC036", raw)) >= 1


def test_query_records_rule_field_value_and_both_texts(clean):
    [query] = queries_of("EC020", edited(clean, vital("SYSBP", "1300"), subject=COMPLETER))
    assert query["USUBJID"] == "FICT-RHI-201-101-001"
    assert (query["FORM"], query["VISIT"], query["RECORD_KEY"]) == ("VS", "V2", "V2/SYSBP")
    assert (query["FIELD"], query["VALUE"], query["STATUS"]) == ("VSORRES", "1300", "OPEN")
    assert query["QUERY_TEXT_ES"] == "SYSBP = 1300 mmHg en la visita V2. El valor está fuera de rango. Por favor confirme o corrija."
    assert query["QUERY_TEXT_EN"] == "SYSBP = 1300 mmHg at visit V2. The value is out of range. Please confirm or correct."
    [point] = read_points(query["QUERIED_DATA"])
    assert (point.form, point.name, point.key) == ("VS", "VSORRES", "V2/SYSBP")


@pytest.mark.parametrize(
    "rule_id, edits, limits",
    [
        ("EC020", [vital("SYSBP", "1300")], ("50", "400")),
        ("EC030", [page("VS", "V4", "15-FEB-2026")], ("SEP", "DEC", "2025")),
        ("EC034", [DAY1, page("VS", "V3", "05-NOV-2025")], ("12", "18")),
        ("EC040", [CONSENTED, change("DM", {}, BRTHDAT="03-MAR-1930")], ("18", "65")),
        ("EC042", run_in("14", "10"), ("80",)),
        ("EC010", [change("DM", {}, SEX="X")], ("M", "F")),
    ],
)
def test_text_never_states_the_limits(clean, rule_id, edits, limits):
    for query in queries_of(rule_id, edited(clean, *edits, subject=COMPLETER)):
        for text in (query["QUERY_TEXT_ES"], query["QUERY_TEXT_EN"]):
            assert not re.search(rf"\b({'|'.join(limits)})\b", text), text
            assert "{" not in text


def test_study_identifier_comes_from_the_raw_record(clean):
    other = [change(form, {}, STUDYID="OTHER-1") for form in ("DM", "VS")]
    raw = edited(clean, *other, vital("SYSBP", "1300"), drop("QS", VISIT="V3"), subject=COMPLETER)
    queries = run_checks(raw)[0]
    assert {q["RULE_ID"] for q in queries} == {"EC005", "EC020"}  # a missing page and an existing record
    assert {(q["STUDYID"], q["USUBJID"]) for q in queries} == {("OTHER-1", "OTHER-1-101-001")}


def test_age_not_calculable_in_both_languages(clean):
    [query] = queries_of("EC040", edited(clean, CONSENTED, change("DM", {}, BRTHDAT="04-SEP-2025"), subject=COMPLETER))
    assert "no calculable" in query["QUERY_TEXT_ES"]
    assert "not calculable" in query["QUERY_TEXT_EN"]


def test_queries_name_only_existing_records(clean):
    raw = edited(clean, change("DM", {}, SEX="X"), drop("VS", VISIT="V3"), subject=COMPLETER)
    for query in run_checks(raw)[0]:
        for point in read_points(query["QUERIED_DATA"]):
            assert point.form in FORMS
            assert point.number is None or 1 <= point.number <= len(raw[point.form])


@pytest.mark.parametrize("module", ["edit_checks", "site_responses", "review_listings"])
def test_modules_are_blind_to_the_seeded_errors(module):
    text = (MODULES / f"{module}.py").read_text(encoding="utf-8").lower()
    assert "defect" not in text and "catalog" not in text
