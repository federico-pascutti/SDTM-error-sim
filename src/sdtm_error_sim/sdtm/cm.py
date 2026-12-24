"""CM: one record per raw medication row; not coded."""

import re

from sdtm_error_sim.sdtm.common import (STUDYID, Row, Study, add_seq, complete, epoch_by_date, iso, spid_order,
                                        study_day_of, usubjid)
from sdtm_error_sim.text import to_ascii

PLAIN_NUMBER = re.compile(r"[0-9]+(\.[0-9]+)?")


def map_cm(study: Study) -> list[Row]:
    rows = []
    for raw in study.raw["CM"]:
        s = study.subjects[usubjid(raw)]
        ongoing = raw["CMONGO"] == "Y"
        start, end = iso(raw["CMSTDAT"]), ("" if ongoing else iso(raw["CMENDAT"]))
        dose_text = raw["CMDSTXT"]
        is_number = PLAIN_NUMBER.fullmatch(dose_text) is not None
        start_date, v1 = complete(start), complete(s.rficdtc)
        prior = start_date is not None and start_date < v1
        rows.append({
            "STUDYID": STUDYID, "DOMAIN": "CM", "USUBJID": s.usubjid, "CMSPID": raw["CMSPID"],
            "CMTRT": to_ascii(raw["CMTRT"]), "CMINDC": to_ascii(raw["CMINDC"]),
            "CMDOSE": float(dose_text) if is_number else None,
            "CMDOSTXT": "" if is_number else to_ascii(dose_text),
            "CMDOSU": raw["CMDOSU"], "CMDOSFRQ": raw["CMDOSFRQ"], "CMROUTE": raw["CMROUTE"],
            "EPOCH": "" if prior else epoch_by_date(start, s), "CMSTDTC": start, "CMENDTC": end,
            "CMSTDY": study_day_of(start, s), "CMENDY": study_day_of(end, s),
            "CMENRTPT": "ONGOING" if ongoing else "", "CMENTPT": s.last_visit if ongoing else "",
        })
    return add_seq(rows, "CM", lambda r: spid_order(r, "CM"))
