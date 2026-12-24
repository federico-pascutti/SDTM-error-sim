"""Dataset and variable metadata read from spec/mapping_spec.csv, the single source of names, labels, types and order."""

import csv
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

SPEC_PATH = Path(__file__).resolve().parents[3] / "spec" / "mapping_spec.csv"


@dataclass(frozen=True)
class Variable:
    name: str
    label: str
    type: str  # "Char" or "Num"
    order: int


@dataclass(frozen=True)
class Dataset:
    name: str
    label: str
    keys: tuple[str, ...]
    variables: tuple[Variable, ...]


@cache
def load(path: Path = SPEC_PATH) -> dict[str, Dataset]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = {}
    for domain in dict.fromkeys(r["domain"] for r in rows):
        mine = [r for r in rows if r["domain"] == domain]
        head = next(r for r in mine if r["variable"] == "_DATASET_")
        keys = re.search(r"Keys: ([^.]+)\.", head["rule"]).group(1)
        variables = sorted(
            (Variable(r["variable"], r["label"], r["type"], int(r["order"]))
             for r in mine if r["variable"] != "_DATASET_" and not r["variable"].startswith("TS_PARAMETERS:")),
            key=lambda v: v.order,
        )
        out[domain] = Dataset(domain, head["label"], tuple(k.strip() for k in keys.split(",")), tuple(variables))
    return out


@cache
def ts_parameter_names(path: Path = SPEC_PATH) -> dict[str, str]:
    """TSPARMCD -> TSPARM, in spec order."""
    with path.open(newline="", encoding="utf-8") as f:
        return {r["variable"].split(":", 1)[1]: r["label"] for r in csv.DictReader(f)
                if r["variable"].startswith("TS_PARAMETERS:")}
