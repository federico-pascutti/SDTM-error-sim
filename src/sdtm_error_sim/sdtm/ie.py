"""IE: criteria not met (raw rows with IEYN = N)."""

from sdtm_error_sim.sdtm.common import (STUDYID, VISIT, VISITNUM, Row, Study, add_seq, epoch_by_visit, iso,
                                        study_day_of, usubjid)
from sdtm_error_sim.text import to_ascii

# Protocol section 4, as listed in spec/mapping_spec.csv (IETEST).
IETEST = {
    "I1": "Signed informed consent before any study procedure",
    "I2": "Age 18 to 65 years at informed consent",
    "I3": "History of SAR to a seasonal pollen for at least 2 years",
    "I4": "Positive skin prick test to a relevant seasonal pollen within 12 months before V1: wheal at least 3 mm "
          "larger than the diluent control, with erythema",
    "I5": "At V1 and at V2: at least 3 of the 4 TNSS symptoms rated 2 (moderate) or 3 (severe)",
    "I6": "Run-in compliance of at least 80 % by tablet count at V2",
    "E1": "Asthma other than mild intermittent asthma",
    "E2": "Use of a prohibited medication within its washout period before V1",
    "E3": "Start of allergen immunotherapy, or a change in its dose, within 1 month before V1",
    "E4": "Pregnant or breastfeeding",
}


def map_ie(study: Study) -> list[Row]:
    rows = []
    for raw in study.raw["IE"]:
        if raw["IEYN"] != "N":
            continue
        s = study.subjects[usubjid(raw)]
        dtc = iso(raw["IEDAT"])
        result = "N" if raw["IECAT"] == "INCLUSION" else "Y"
        rows.append({
            "STUDYID": STUDYID, "DOMAIN": "IE", "USUBJID": s.usubjid, "IETESTCD": raw["IETESTCD"],
            "IETEST": to_ascii(IETEST[raw["IETESTCD"]]), "IECAT": raw["IECAT"], "IEORRES": result,
            "IESTRESC": result, "VISITNUM": VISITNUM[raw["VISIT"]], "VISIT": VISIT[raw["VISIT"]],
            "EPOCH": epoch_by_visit(raw["VISIT"], s), "IEDTC": dtc, "IEDY": study_day_of(dtc, s),
        })
    return add_seq(rows, "IE", lambda r: (r["IEDTC"], r["IETESTCD"]))
