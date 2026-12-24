"""File-level checks on the XPT v5 and Dataset-JSON output."""

import json
from pathlib import Path

import pyreadstat
import pytest

from sdtm_error_sim.sdtm import spec

DOMAINS = ("DM", "IE", "MH", "AE", "CM", "EX", "DA", "VS", "QS", "DS", "TS")
CORE_SCHEMA = Path(__file__).resolve().parents[1] / "tools" / "core" / "core" / "resources" / "schema" / "dataset.schema.json"


def test_every_domain_written(study_dirs):
    out = study_dirs["out"]
    assert sorted(p.name for p in out.glob("*.xpt")) == sorted(f"{d.lower()}.xpt" for d in DOMAINS)
    assert sorted(p.name for p in out.glob("*.json")) == sorted(f"{d.lower()}.json" for d in DOMAINS)


@pytest.mark.parametrize("domain", DOMAINS)
def test_xpt_v5_limits(study_dirs, domain):
    frame, meta = pyreadstat.read_xport(str(study_dirs["out"] / f"{domain.lower()}.xpt"))
    assert meta.table_name == domain
    assert meta.file_label and len(meta.file_label) <= 40
    for name in meta.column_names:
        assert len(name) <= 8 and name == name.upper(), name
    for name, label in zip(meta.column_names, meta.column_labels):
        assert label and len(label) <= 40, (name, label)
    assert meta.column_names == [v.name for v in spec.load()[domain].variables]
    for name in meta.column_names:
        if frame[name].dtype == object:
            for value in frame[name]:
                assert len(value.encode("ascii")) <= 200, (name, value)  # also fails on non-ASCII text


@pytest.mark.parametrize("domain", DOMAINS)
def test_json_matches_xpt(study_dirs, domain):
    doc = json.loads((study_dirs["out"] / f"{domain.lower()}.json").read_text(encoding="ascii"))
    frame, _ = pyreadstat.read_xport(str(study_dirs["out"] / f"{domain.lower()}.xpt"))
    assert doc["records"] == len(doc["rows"]) == len(frame)
    assert [c["name"] for c in doc["columns"]] == list(frame.columns)
    assert doc["datasetJSONVersion"] == "1.1.0" and doc["name"] == domain


@pytest.mark.skipif(not CORE_SCHEMA.exists(), reason="CORE is not installed in tools/core/ (not committed)")
@pytest.mark.parametrize("domain", DOMAINS)
def test_json_against_core_schema(study_dirs, domain):
    import jsonschema

    schema = json.loads(CORE_SCHEMA.read_text(encoding="utf-8"))
    doc = json.loads((study_dirs["out"] / f"{domain.lower()}.json").read_text(encoding="ascii"))
    jsonschema.validate(doc, schema)
