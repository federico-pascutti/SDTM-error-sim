"""Controlled terminology checks against the NCI EVS SDTM CT file downloaded by make reference.

Every crf_spec.csv value whose note names a CT codelist, and every fixed CT value written by the mapping, must exist
in SDTM CT 2026-09-25. A mismatch is reported to the user, never guessed. Skipped when reference/ has no CT file.
"""

import csv
import re
from collections import defaultdict
from pathlib import Path

import pytest

from sdtm_error_sim.reference import CT_FILE
from sdtm_error_sim.sdtm.da import DATEST
from sdtm_error_sim.sdtm.spec import ts_parameter_names
from sdtm_error_sim.sdtm.ts import CT, FIXED
from sdtm_error_sim.sdtm.vs import VSTEST

ROOT = Path(__file__).resolve().parents[1]
CT_PATH = ROOT / "reference" / CT_FILE
pytestmark = pytest.mark.skipif(not CT_PATH.exists(), reason=f"run make reference first ({CT_PATH} missing)")


def load_ct():
    """codelist short name -> {submission value: term code}, and term code -> {codelist short name: value}."""
    with CT_PATH.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    names = {r["Code"]: r["CDISC Submission Value"] for r in rows if not r["Codelist Code"]}
    terms, codes = defaultdict(dict), defaultdict(dict)
    for r in rows:
        if r["Codelist Code"]:
            terms[names[r["Codelist Code"]]][r["CDISC Submission Value"]] = r["Code"]
            codes[r["Code"]][names[r["Codelist Code"]]] = r["CDISC Submission Value"]
    return terms, codes


def test_crf_spec_values_exist_in_ct():
    terms, _ = load_ct()
    with (ROOT / "study" / "crf_spec.csv").open(newline="", encoding="utf-8") as f:
        crf = list(csv.DictReader(f))
    problems = []
    for row in crf:
        match = re.search(r"CT codelists? ([A-Z]+)(?: and ([A-Z]+))?", row["note"])
        if not match:
            continue
        lists = [name for name in match.groups() if name]
        allowed = set()
        for name in lists:
            if name not in terms:
                problems.append(f"{row['form']}.{row['field']}: codelist {name} not in CT")
            allowed |= set(terms.get(name, {}))
        for value in (v.strip() for v in row["allowed_values"].split(";")):
            if value and value not in allowed:
                problems.append(f"{row['form']}.{row['field']}: {value!r} not in {lists}")
    assert problems == []


def test_fixed_test_names_match_ct():
    terms, codes = load_ct()
    for testcd, test in VSTEST.items():
        assert codes[terms["VSTESTCD"][testcd]]["VSTEST"] == test
    for testcd, test in DATEST.items():
        assert codes[terms["DATESTCD"][testcd]]["DATEST"] == test
    for parmcd, parm in ts_parameter_names().items():
        assert codes[terms["TSPARMCD"][parmcd]]["TSPARM"] == parm, parmcd


def test_ts_value_codes_match_ct():
    _, codes = load_ct()
    for parmcd, values in FIXED.items():
        for value, valcd, ref in values:
            if ref == CT:
                assert value in codes[valcd].values(), (parmcd, value, valcd)
