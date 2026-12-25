"""MH: one record per raw medical history row; not coded."""

from sdtm_error_sim.sdtm.common import STUDYID, Row, Study, add_seq, iso, spid_order, study_day_of, usubjid
from sdtm_error_sim.text import to_ascii


def map_mh(study: Study) -> list[Row]:
    rows = []
    for raw in study.raw["MH"]:
        s = study.subjects[usubjid(raw)]
        ongoing = raw["MHONGO"] == "Y"
        start, end = iso(raw["MHSTDAT"]), "" if ongoing else iso(raw["MHENDAT"])
        rows.append({
            "STUDYID": STUDYID, "DOMAIN": "MH", "USUBJID": s.usubjid, "MHSPID": raw["MHSPID"],
            "MHTERM": to_ascii(raw["MHTERM"]), "MHDTC": s.rficdtc, "MHSTDTC": start,
            "MHENDTC": end, "MHDY": study_day_of(s.rficdtc, s),
            "MHSTDY": study_day_of(start, s), "MHENDY": study_day_of(end, s),
            "MHENRTPT": "ONGOING" if ongoing else "", "MHENTPT": s.rficdtc if ongoing else "",
        })
    return add_seq(rows, "MH", lambda r: spid_order(r, "MH"))
