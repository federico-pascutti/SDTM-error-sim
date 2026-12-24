"""EX: the run-in interval and each double-blind interval, with the treatment from the randomization list."""

from sdtm_error_sim.sdtm.common import STUDYID, Row, Study, add_seq, iso, study_day_of, usubjid

EXTRT = {"FICT-001 10 mg": "FICT-001", "PLACEBO": "PLACEBO"}
EXDOSE = {"FICT-001": 10, "PLACEBO": 0}  # mg per tablet (protocol section 1)
DOSE_FORM = {"TABLET": "TABLET"}


def map_ex(study: Study) -> list[Row]:
    rows = []
    for raw in study.raw["EX"]:
        s = study.subjects[usubjid(raw)]
        start, end = iso(raw["EXSTDAT"]), iso(raw["EXENDAT"])
        run_in = start == s.run_in_start
        treatment = "PLACEBO" if run_in else EXTRT[s.arm]
        rows.append({
            "STUDYID": STUDYID, "DOMAIN": "EX", "USUBJID": s.usubjid, "EXTRT": treatment,
            "EXDOSE": EXDOSE[treatment], "EXDOSU": "mg", "EXDOSFRM": DOSE_FORM[raw["EXDOSU"]],
            "EXDOSFRQ": raw["EXDOSFRQ"], "EXROUTE": raw["EXROUTE"], "EPOCH": "RUN-IN" if run_in else "TREATMENT",
            "EXSTDTC": start, "EXENDTC": end, "EXSTDY": study_day_of(start, s), "EXENDY": study_day_of(end, s),
        })
    return add_seq(rows, "EX", lambda r: r["EXSTDTC"])
