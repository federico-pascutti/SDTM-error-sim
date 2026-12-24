"""TS: one record per trial summary parameter value (values from protocol section 1, as in the spec)."""

from sdtm_error_sim.sdtm.common import STUDYID, Row
from sdtm_error_sim.sdtm.spec import ts_parameter_names
from sdtm_error_sim.text import to_ascii

CT, ISO3166, ISO8601 = "CDISC CT", "ISO 3166", "ISO 8601"
CT_VERSION = "2026-09-25"

# TSPARMCD -> list of (TSVAL, TSVALCD, TSVCDREF); TSVAL "" with TSVALNF in NULL_FLAVOR.
FIXED = {
    "TITLE": [("A Phase II, Randomized, Double-Blind, Placebo-Controlled Study of FICT-001 10 mg in Seasonal "
               "Allergic Rhinitis (fictional study)", "", "")],
    "SPONSOR": [("Fictional Sponsor", "", "")],
    "TPHASE": [("PHASE II TRIAL", "C15601", CT)],
    "INDIC": [("Seasonal allergic rhinitis", "", "")],  # no SNOMED CT code: expected CORE finding
    "HLTSUBJI": [("N", "C49487", CT)],
    "TRT": [("FICT-001", "", "")],
    "PCLAS": [("H1 antihistamine", "", "")],
    "DOSE": [("10", "", "")],
    "DOSU": [("mg", "C28253", CT)],
    "DOSFRQ": [("QD", "C25473", CT)],
    "ROUTE": [("ORAL", "C38288", CT)],
    "DOSFRM": [("TABLET", "C42998", CT)],
    "TCNTRL": [("PLACEBO", "C49648", CT)],
    "TBLIND": [("DOUBLE BLIND", "C15228", CT)],
    "RANDOM": [("Y", "C49488", CT)],
    "RANDQT": [("0.5", "", "")],
    "STRATFCT": [("SITE", "", "")],
    "INTMODEL": [("PARALLEL", "C82639", CT)],
    "INTTYPE": [("DRUG", "C1909", CT)],
    "STYPE": [("INTERVENTIONAL", "C98388", CT)],
    "TTYPE": [("EFFICACY", "C49666", CT), ("SAFETY", "C49667", CT)],
    "TINDTP": [("TREATMENT", "C49656", CT)],
    "NARMS": [("2", "", "")],
    "PLANSUB": [("60", "", "")],
    "AGEMIN": [("P18Y", "", ISO8601)],
    "AGEMAX": [("P65Y", "", ISO8601)],
    "SEXPOP": [("BOTH", "C49636", CT)],
    "FCNTRY": [("ARG", "ARG", ISO3166), ("CHL", "CHL", ISO3166), ("MEX", "MEX", ISO3166)],
    "PTRTDUR": [("P4W", "", ISO8601)],
    "ADDON": [("N", "C49487", CT)],
    "DCUTDTC": [("2025-12-31", "", ISO8601)],
    "REGID": [("", "", "")],
    "SDTIGVER": [("3.4", "", "")],
    "SDTMVER": [("2.0", "", "")],
}
NULL_FLAVOR = {"REGID": "NA"}


def map_ts(dm: list[Row]) -> list[Row]:
    derived = {
        "ACTSUB": [(str(sum(1 for r in dm if r["ARMCD"])), "", "")],
        "SSTDTC": [(min(r["RFICDTC"] for r in dm), "", ISO8601)],
        "SENDTC": [(max(r["RFPENDTC"] for r in dm), "", ISO8601)],
    }
    values = FIXED | derived
    names = ts_parameter_names()
    missing = set(names) ^ set(values)
    if missing:
        raise ValueError(f"TS parameters differ from the spec: {sorted(missing)}")
    rows = []
    for code, name in names.items():
        for seq, (val, valcd, ref) in enumerate(values[code], start=1):
            rows.append({
                "STUDYID": STUDYID, "DOMAIN": "TS", "TSSEQ": seq, "TSPARMCD": code, "TSPARM": name,
                "TSVAL": to_ascii(val), "TSVALNF": NULL_FLAVOR.get(code, ""), "TSVALCD": valcd,
                "TSVCDREF": ref, "TSVCDVER": CT_VERSION if ref == CT else "",
            })
    return rows
