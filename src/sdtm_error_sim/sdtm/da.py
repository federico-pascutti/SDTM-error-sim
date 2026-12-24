"""DA: tablets dispensed and returned."""

from sdtm_error_sim.sdtm.common import (STUDYID, VISIT, VISITNUM, Row, Study, add_seq, epoch_by_visit, iso, number,
                                        study_day_of, usubjid)

DATEST = {"DISPAMT": "Dispensed Amount", "RETAMT": "Returned Amount"}


def map_da(study: Study) -> list[Row]:
    rows = []
    for raw in study.raw["DA"]:
        s = study.subjects[usubjid(raw)]
        dtc = iso(raw["DADAT"])
        rows.append({
            "STUDYID": STUDYID, "DOMAIN": "DA", "USUBJID": s.usubjid, "DAREFID": raw["DAREFID"],
            "DATESTCD": raw["DATESTCD"], "DATEST": DATEST[raw["DATESTCD"]], "DAORRES": raw["DAORRES"],
            "DAORRESU": raw["DAORRESU"], "DASTRESC": raw["DAORRES"], "DASTRESN": number(raw["DAORRES"]),
            "DASTRESU": raw["DAORRESU"], "VISITNUM": VISITNUM[raw["VISIT"]], "VISIT": VISIT[raw["VISIT"]],
            "EPOCH": epoch_by_visit(raw["VISIT"], s), "DADTC": dtc, "DADY": study_day_of(dtc, s),
        })
    # RETAMT before DISPAMT on the same day: the old bottle comes back before the new one goes out.
    return add_seq(rows, "DA", lambda r: (r["DADTC"], r["DATESTCD"] != "RETAMT", r["DAREFID"]))
