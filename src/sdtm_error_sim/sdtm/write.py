"""Write each domain as SAS transport v5 (<domain>.xpt) and Dataset-JSON 1.1 (<domain>.json)."""

import json
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import pandas as pd
import pyreadstat

from sdtm_error_sim.sdtm.common import STUDYID, Row
from sdtm_error_sim.sdtm.spec import Dataset

# Num variables written as integers in Dataset-JSON; every other Num is a double.
INTEGER_SUFFIXES = ("SEQ", "DY")
INTEGERS = {"AGE", "VISITNUM", "AELLTCD", "AEPTCD", "AEHLTCD", "AEHLGTCD", "AEBDSYCD", "AESOCCD"}


def is_integer(name: str) -> bool:
    return name in INTEGERS or name.endswith(INTEGER_SUFFIXES)


def check_rows(ds: Dataset, rows: list[Row]) -> None:
    names = {v.name for v in ds.variables}
    for r in rows:
        extra = set(r) - names
        if extra:
            raise ValueError(f"{ds.name}: variables not in the spec: {sorted(extra)}")


def char_length(rows: list[Row], name: str) -> int:
    return max([len(str(r.get(name, "")).encode("ascii")) for r in rows] + [1])


def write_xpt(ds: Dataset, rows: list[Row], path: Path) -> None:
    data = {}
    for v in ds.variables:
        if v.type == "Char":
            data[v.name] = pd.Series([r.get(v.name, "") or "" for r in rows], dtype="object")
        else:
            data[v.name] = pd.Series([r.get(v.name) for r in rows], dtype="float64")
    frame = pd.DataFrame(data, columns=[v.name for v in ds.variables])
    pyreadstat.write_xport(
        frame, str(path), file_label=ds.label, column_labels=[v.label for v in ds.variables],
        table_name=ds.name, file_format_version=5,
        variable_format={v.name: f"${char_length(rows, v.name)}." for v in ds.variables if v.type == "Char"},
    )


def json_value(value, is_char: bool, integer: bool):
    if is_char:
        return None if value in ("", None) else value
    if value is None:
        return None
    return int(value) if integer else float(value)


def write_json(ds: Dataset, rows: list[Row], path: Path) -> None:
    columns = []
    for v in ds.variables:
        column = {"itemOID": f"IT.{ds.name}.{v.name}", "name": v.name, "label": v.label}
        if v.type == "Char":
            column.update(dataType="string", length=char_length(rows, v.name))
        else:
            column["dataType"] = "integer" if is_integer(v.name) else "double"
        if v.name in ds.keys:
            column["keySequence"] = ds.keys.index(v.name) + 1
        columns.append(column)
    now = datetime.now().replace(microsecond=0).isoformat()
    document = {
        "datasetJSONCreationDateTime": now,
        "datasetJSONVersion": "1.1.0",
        "fileOID": f"{STUDYID}.{ds.name}",
        "dbLastModifiedDateTime": now,
        "originator": "Fictional Sponsor",
        "sourceSystem": {"name": "sdtm-error-sim", "version": version("sdtm-error-sim")},
        "studyOID": STUDYID,
        "metaDataVersionOID": f"MDV.{STUDYID}",
        "itemGroupOID": f"IG.{ds.name}",
        "records": len(rows),
        "name": ds.name,
        "label": ds.label,
        "columns": columns,
        "rows": [[json_value(r.get(v.name), v.type == "Char", is_integer(v.name)) for v in ds.variables]
                 for r in rows],
    }
    path.write_text(json.dumps(document, ensure_ascii=True, indent=1) + "\n", encoding="ascii")


def write_domain(ds: Dataset, rows: list[Row], out: Path) -> None:
    check_rows(ds, rows)
    write_xpt(ds, rows, out / f"{ds.name.lower()}.xpt")
    write_json(ds, rows, out / f"{ds.name.lower()}.json")
