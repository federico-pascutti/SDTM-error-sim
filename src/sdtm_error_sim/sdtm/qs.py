"""QS: the four TNSS items plus a derived total per subject and visit (sponsor-defined codes)."""

from sdtm_error_sim.sdtm.common import (STUDYID, VISIT, VISITNUM, Row, Study, add_seq, epoch_by_visit,
                                        flag_last_before_exposure, iso, number, study_day_of, usubjid)

QSCAT = "TOTAL NASAL SYMPTOM SCORE"
ITEMS = ("TNSS01", "TNSS02", "TNSS03", "TNSS04")
QSTEST = {
    "TNSS01": "TNSS01-Rhinorrhea", "TNSS02": "TNSS02-Nasal Congestion", "TNSS03": "TNSS03-Nasal Itching",
    "TNSS04": "TNSS04-Sneezing", "TNSSTOT": "TNSS-Total Score",
}
TEST_ORDER = list(QSTEST)


def record(s, visit: str, dtc: str, testcd: str, orres: str, stresc: str, derived: bool) -> Row:
    return {
        "STUDYID": STUDYID, "DOMAIN": "QS", "USUBJID": s.usubjid, "QSTESTCD": testcd, "QSTEST": QSTEST[testcd],
        "QSCAT": QSCAT, "QSORRES": orres, "QSSTRESC": stresc, "QSSTRESN": number(stresc),
        "QSDRVFL": "Y" if derived else "", "VISITNUM": VISITNUM[visit], "VISIT": VISIT[visit],
        "EPOCH": epoch_by_visit(visit, s), "QSDTC": dtc, "QSDY": study_day_of(dtc, s), "QSEVLINT": "-PT12H",
    }


def map_qs(study: Study) -> list[Row]:
    rows = []
    items: dict[tuple, dict[str, str]] = {}
    for raw in study.raw["QS"]:
        s = study.subjects[usubjid(raw)]
        dtc = iso(raw["QSDAT"])
        rows.append(record(s, raw["VISIT"], dtc, raw["QSTESTCD"], raw["QSORRES"], raw["QSORRES"], False))
        items.setdefault((s.usubjid, raw["VISIT"], dtc), {})[raw["QSTESTCD"]] = raw["QSORRES"]
    for (key, visit, dtc), scores in items.items():
        if all(scores.get(item, "") != "" for item in ITEMS):
            total = sum(int(scores[item]) for item in ITEMS)
            rows.append(record(study.subjects[key], visit, dtc, "TNSSTOT", "", str(total), True))
    add_seq(rows, "QS", lambda r: (r["VISITNUM"], TEST_ORDER.index(r["QSTESTCD"])))
    flag_last_before_exposure(rows, "QS", study.subjects)
    return rows
