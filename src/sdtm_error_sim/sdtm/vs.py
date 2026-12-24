"""VS: one record per raw vital sign; collected units are the standard units."""

from sdtm_error_sim.sdtm.common import (STUDYID, VISIT, VISITNUM, Row, Study, add_seq, epoch_by_visit,
                                        flag_last_before_exposure, iso, number, study_day_of, usubjid)

VSTEST = {
    "SYSBP": "Systolic Blood Pressure", "DIABP": "Diastolic Blood Pressure", "PULSE": "Pulse Rate",
    "TEMP": "Temperature", "HEIGHT": "Height", "WEIGHT": "Weight",
}
TEST_ORDER = list(VSTEST)


def map_vs(study: Study) -> list[Row]:
    rows = []
    for raw in study.raw["VS"]:
        s = study.subjects[usubjid(raw)]
        dtc = iso(raw["VSDAT"])
        rows.append({
            "STUDYID": STUDYID, "DOMAIN": "VS", "USUBJID": s.usubjid, "VSTESTCD": raw["VSTESTCD"],
            "VSTEST": VSTEST[raw["VSTESTCD"]], "VSPOS": raw["VSPOS"], "VSORRES": raw["VSORRES"],
            "VSORRESU": raw["VSORRESU"], "VSSTRESC": raw["VSORRES"], "VSSTRESN": number(raw["VSORRES"]),
            "VSSTRESU": raw["VSORRESU"], "VISITNUM": VISITNUM[raw["VISIT"]], "VISIT": VISIT[raw["VISIT"]],
            "EPOCH": epoch_by_visit(raw["VISIT"], s), "VSDTC": dtc, "VSDY": study_day_of(dtc, s),
        })
    add_seq(rows, "VS", lambda r: (r["VISITNUM"], TEST_ORDER.index(r["VSTESTCD"])))
    flag_last_before_exposure(rows, "VS", study.subjects)
    return rows
