"""Shared fixture: generate a raw study with the default seed in a temporary folder and map it to SDTM.

pytest therefore works on a fresh clone, without make raw or make sdtm.
"""

import json
from pathlib import Path

import pytest

from sdtm_error_sim.generate_raw import DEFAULT_SEED, write_study
from sdtm_error_sim.sdtm.run import write_study as write_sdtm


@pytest.fixture(scope="session")
def study_dirs(tmp_path_factory) -> dict[str, Path]:
    root = tmp_path_factory.mktemp("study")
    write_study(root / "raw", DEFAULT_SEED)
    out = root / "sdtm"
    write_sdtm(root / "raw" / "clean", root / "raw" / "randomization_list.csv", out)
    return {"raw": root / "raw" / "clean", "randomization": root / "raw" / "randomization_list.csv", "out": out}


@pytest.fixture(scope="session")
def sdtm(study_dirs) -> dict[str, list[dict]]:
    """Every domain as a list of dicts, read back from its Dataset-JSON file."""
    out = {}
    for path in sorted(study_dirs["out"].glob("*.json")):
        doc = json.loads(path.read_text(encoding="ascii"))
        names = [c["name"] for c in doc["columns"]]
        out[doc["name"]] = [dict(zip(names, row)) for row in doc["rows"]]
    return out
