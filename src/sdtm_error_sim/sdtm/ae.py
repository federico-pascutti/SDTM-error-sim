"""AE: one record per raw adverse event, coded with the fake dictionary.

A term with no dictionary match keeps its coding variables null and goes to the uncoded-terms report.
"""

import csv
from pathlib import Path

from sdtm_error_sim.sdtm.common import (STUDYID, Row, Study, add_seq, epoch_by_date, iso, spid_order,
                                        study_day_of, usubjid)
from sdtm_error_sim.text import to_ascii

DICTIONARY = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "fake_dictionary.csv"
# SDTM variable -> dictionary column.
CODING = {
    "AELLT": "llt", "AELLTCD": "llt_code", "AEDECOD": "pt", "AEPTCD": "pt_code", "AEHLT": "hlt",
    "AEHLTCD": "hlt_code", "AEHLGT": "hlgt", "AEHLGTCD": "hlgt_code", "AEBODSYS": "soc", "AEBDSYCD": "soc_code",
    "AESOC": "soc", "AESOCCD": "soc_code",
}
SERIOUS = ("AESCONG", "AESDISAB", "AESDTH", "AESHOSP", "AESLIFE", "AESMIE")


def load_dictionary(path: Path = DICTIONARY) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return {r["term"]: r for r in csv.DictReader(f)}


def code(term: str, dictionary: dict[str, dict[str, str]]) -> Row | None:
    entry = dictionary.get(term.upper())
    if entry is None:
        return None
    return {var: int(entry[col]) if var.endswith("CD") else entry[col] for var, col in CODING.items()}


def map_ae(study: Study, dictionary: dict[str, dict[str, str]]) -> tuple[list[Row], list[Row]]:
    rows, uncoded = [], []
    for raw in study.raw["AE"]:
        s = study.subjects[usubjid(raw)]
        term = to_ascii(raw["AETERM"])
        coded = code(term, dictionary)
        if coded is None:
            uncoded.append({"USUBJID": s.usubjid, "AESPID": raw["AESPID"], "AETERM": term})
            coded = {var: (None if var.endswith("CD") else "") for var in CODING}
        ongoing = raw["AEONGO"] == "Y"
        start, end = iso(raw["AESTDAT"]), ("" if ongoing else iso(raw["AEENDAT"]))
        row = {"STUDYID": STUDYID, "DOMAIN": "AE", "USUBJID": s.usubjid, "AESPID": raw["AESPID"], "AETERM": term}
        row.update(coded)
        row.update({
            "AESEV": raw["AESEV"], "AESER": raw["AESER"], "AEACN": raw["AEACN"], "AEREL": raw["AEREL"],
            "AEOUT": raw["AEOUT"],
        })
        row.update({name: raw[name] for name in SERIOUS})
        row.update({
            "EPOCH": epoch_by_date(start, s), "AESTDTC": start, "AEENDTC": end,
            "AESTDY": study_day_of(start, s), "AEENDY": study_day_of(end, s),
            "AEENRTPT": "ONGOING" if ongoing else "", "AEENTPT": s.last_visit if ongoing else "",
        })
        rows.append(row)
    return add_seq(rows, "AE", lambda r: spid_order(r, "AE")), uncoded
