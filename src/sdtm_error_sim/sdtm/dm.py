"""DM: one record per screened subject."""

from datetime import date

from sdtm_error_sim.dates import age_at, parse_raw
from sdtm_error_sim.sdtm.common import STUDYID, Row, Study, add_seq, iso, study_day_of

ARMCD = {"FICT-001 10 mg": "FICT001", "PLACEBO": "PLACEBO"}
COUNTRY = {"101": "ARG", "102": "CHL", "103": "MEX"}


def map_dm(study: Study) -> list[Row]:
    rows = []
    for raw in study.raw["DM"]:
        s = study.subjects[f"{raw['STUDYID']}-{raw['SITEID']}-{raw['SUBJID']}"]
        birth = parse_raw(raw["BRTHDAT"]).to_date()
        rows.append({
            "STUDYID": STUDYID, "DOMAIN": "DM", "USUBJID": s.usubjid, "SUBJID": f"{raw['SITEID']}-{raw['SUBJID']}",
            "RFSTDTC": s.rfstdtc, "RFENDTC": s.rfendtc, "RFXSTDTC": s.rfxstdtc, "RFXENDTC": s.rfxendtc,
            "RFICDTC": s.rficdtc, "RFPENDTC": s.rfpendtc, "DTHDTC": "", "DTHFL": "",
            "SITEID": raw["SITEID"], "BRTHDTC": iso(raw["BRTHDAT"]),
            "AGE": age_at(birth, date.fromisoformat(s.rficdtc)), "AGEU": "YEARS",
            "SEX": raw["SEX"], "RACE": raw["RACE"], "ETHNIC": raw["ETHNIC"],
            "ARMCD": ARMCD.get(s.arm, ""), "ARM": s.arm, "ACTARMCD": ARMCD.get(s.arm, ""), "ACTARM": s.arm,
            "ARMNRS": "SCREEN FAILURE" if s.screen_failure else "", "ACTARMUD": "",
            "COUNTRY": COUNTRY[raw["SITEID"]], "DMDTC": s.rficdtc, "DMDY": study_day_of(s.rficdtc, s),
        })
    rows.sort(key=lambda r: r["USUBJID"])
    return rows
