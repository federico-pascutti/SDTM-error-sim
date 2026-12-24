"""DS: one record per raw disposition event or protocol milestone."""

from sdtm_error_sim.sdtm.common import STUDYID, Row, Study, add_seq, epoch_by_visit, iso, study_day_of, usubjid
from sdtm_error_sim.text import to_ascii


def map_ds(study: Study) -> list[Row]:
    rows = []
    for raw in study.raw["DS"]:
        s = study.subjects[usubjid(raw)]
        dtc = iso(raw["DSSTDAT"])
        rows.append({
            "STUDYID": STUDYID, "DOMAIN": "DS", "USUBJID": s.usubjid, "DSTERM": to_ascii(raw["DSTERM"]),
            "DSDECOD": raw["DSDECOD"], "DSCAT": raw["DSCAT"], "EPOCH": epoch_by_visit(raw["VISIT"], s),
            "DSSTDTC": dtc, "DSSTDY": study_day_of(dtc, s),
        })
    return add_seq(rows, "DS", lambda r: (r["DSSTDTC"], r["DSCAT"] != "PROTOCOL MILESTONE"))
