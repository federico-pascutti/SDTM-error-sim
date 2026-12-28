"""Match the seeded defects to queries and CORE findings and write the detection matrix.

python -m sdtm_error_sim.score --out output/results

Everything is computed from the catalog, the injection log, the query log and the CORE reports. docs/core_findings.md,
spec/mapping_spec.csv, the SDTM datasets and the review listings are only read to look things up. The rules are in
docs/scoring_readings.md.
"""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from sdtm_error_sim.edit_checks import RECORD_KEYS, Point, read_points
from sdtm_error_sim.generate_raw import write_csv
from sdtm_error_sim.inject import SDTM_KEYS, catalog_variables, load_catalog, read_domains, sdtm_key
from sdtm_error_sim.sdtm.common import VISIT, Row, iso, read_csv
from sdtm_error_sim.sdtm.spec import SPEC_PATH

CORE_FINDINGS = Path(__file__).resolve().parents[2] / "docs" / "core_findings.md"
CREDIT_COLUMN = "Can credit a defect in Phase 6"
BASES = ("listed", "message", "derived")  # in order of preference
STRICT = ("listed", "message")
# Which column of each review listing holds the record key of a domain.
LISTING_KEYS = {
    "RL001": {"VS": ("VISIT", "VSTESTCD")}, "RL002": {"CM": ("CMSPID",)}, "RL003": {"AE": ("AESPID",)},
    "RL004": {"AE": ("AESPID",), "MH": ("MHSPID",)},
}
MATRIX_COLUMNS = [
    "DEFECT_ID", "STAGE", "DOMAIN", "VARIABLE", "USUBJID", "DESCRIPTION", "EXPECTED_LAYER", "CONFIDENCE", "LAYER", "LAYER_STRICT",
    "AS_EXPECTED", "AS_EXPECTED_STRICT", "MATCH_BASIS", "RULES", "RECORDS_SEEDED", "RECORDS_DETECTED", "IN_LISTING",
]
FALSE_POSITIVE_COLUMNS = [
    "SOURCE", "RULE_ID", "USUBJID", "DOMAIN", "RECORD_KEY", "VARIABLES", "TEXT", "SAME_RULE_AS_MATCHED_DETECTION",
    "SUBJECT_HAS_DEFECT",
]
SUMMARY_COLUMNS = ["SECTION", "ITEM", "STRICT", "INCLUSIVE"]
RecordId = tuple[str, str, str]  # USUBJID, domain, record key


# ---------------------------------------------------------------- inputs
def rules_without_credit(path: Path = CORE_FINDINGS) -> set[str]:
    """The CORE rules marked "no" in the findings table of docs/core_findings.md."""
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("|")]
    header = next(i for i, row in enumerate(rows) if CREDIT_COLUMN in row)
    column = rows[header].index(CREDIT_COLUMN)
    return {row[0] for row in rows[header + 1:] if len(row) == len(rows[header]) and re.match(r"no\b", row[column])}


def sdtm_names(path: Path = SPEC_PATH) -> dict[tuple[str, str], set[str]]:
    """(form, raw field) -> SDTM variables that hold its value: collected on the CRF, or a copy of such a variable."""
    names: dict[tuple[str, str], set[str]] = {}
    spec = read_csv(path)
    for row in spec:
        for form, raw_field in re.findall(r"\b([A-Z]{2})\.([A-Z]+)", row["source"]) if row["origin"] == "CRF" else []:
            if form == row["domain"]:
                names.setdefault((form, raw_field), set()).add(row["variable"])
    for row in spec:  # in spec order, so a copy of a copy is found too
        copied = re.match(r"(?:=|Numeric) ([A-Z]+)", row["rule"])
        if copied and not row["source"]:
            for (form, _), variables in names.items():
                if form == row["domain"] and copied.group(1) in variables:
                    variables.add(row["variable"])
    return names


@dataclass(frozen=True)
class Finding:
    rule: str
    message: str
    domain: str
    usubjid: str
    key: str | None  # None when the finding is about the whole dataset
    variables: tuple[str, ...]

    @property
    def record(self) -> RecordId:
        return self.usubjid, self.domain, self.key

    def basis(self, names: set[str]) -> str:
        """"listed", "message" or "": how the finding names one of these variables."""
        if names & set(self.variables):
            return "listed"
        text = self.message.replace("--", self.domain)
        return "message" if any(re.search(rf"\b{name}\b", text) for name in names) else ""


def read_core(report: dict, domains: dict[str, list[Row]]) -> list[Finding]:
    """The findings of a CORE report. The row number is only used to look up the record key in the dataset."""
    findings = []
    for issue in report["Issue_Details"]:
        domain, key = issue["dataset"], None
        if issue["row"] != "":
            row = domains[domain][int(issue["row"]) - 1]
            if issue["USUBJID"] and row["USUBJID"] != issue["USUBJID"]:
                raise ValueError(f"{issue['core_id']}: row {issue['row']} of {domain} is not of {issue['USUBJID']}")
            key = sdtm_key(domain, row)
        findings.append(Finding(issue["core_id"], issue["message"], domain, issue["USUBJID"], key, tuple(issue["variables"])))
    return findings


# ---------------------------------------------------------------- defects
@dataclass
class Defect:
    entry: dict
    log: list[dict[str, str]]
    names: set[str]  # catalog variables under their SDTM names
    records: dict[RecordId, set[str]]  # seeded records as they are in output/seeded -> their derived variables
    query_rules: dict[str, set[str]] = field(default_factory=dict)  # rule -> records detected
    core_rules: dict[tuple[str, str], set[str]] = field(default_factory=dict)  # (rule, basis) -> records detected

    @property
    def basis(self) -> str:
        return min((basis for _, basis in self.core_rules), key=BASES.index, default="")

    def layer(self, bases: tuple[str, ...] = BASES) -> int:
        if self.query_rules:
            return 1
        return 2 if self.basis in bases else 3


def sdtm_record(row: dict[str, str], names: dict[tuple[str, str], set[str]], domains: dict[str, list[Row]]) -> list[RecordId]:
    """Where a logged record is in the seeded SDTM datasets. A raw EX record is found by the value that was seeded."""
    usubjid, domain = row["USUBJID"], row["DOMAIN"]
    if row["STAGE"] == "sdtm":
        return [(usubjid, domain, row["RECORD_KEY"])]
    parts = row["RECORD_KEY"].split("/")
    if domain == "DM":
        return [(usubjid, domain, "")]
    if domain == "EX":
        value = iso(row["SEEDED_VALUE"]) if row["VARIABLE"].endswith("DAT") else row["SEEDED_VALUE"]
        return [(usubjid, domain, sdtm_key(domain, r)) for r in domains["EX"] if r["USUBJID"] == usubjid
                and any(r[name] == value for name in names[domain, row["VARIABLE"]])]
    if SDTM_KEYS[domain][0] == "VISIT":
        return [(usubjid, domain, f"{VISIT[parts[0]]}/{parts[1]}")]
    return [(usubjid, domain, parts[0])]


def read_defects(catalog: dict[str, dict], log: list[dict[str, str]], names: dict[tuple[str, str], set[str]],
                 domains: dict[str, list[Row]]) -> dict[str, Defect]:
    defects = {}
    for defect_id, entry in catalog.items():
        rows = [r for r in log if r["DEFECT_ID"] == defect_id]
        if not rows:
            raise ValueError(f"{defect_id} is not in the injection log")
        variables = catalog_variables(entry)
        if entry["stage"] == "raw":
            sdtm = set().union(*(names[entry["domain"], name] for name in variables))
        else:
            sdtm = set(variables)
        moved = {r["RECORD_KEY"]: r["SEEDED_VALUE"] for r in rows if r["VARIABLE"] == "USUBJID"}
        records: dict[RecordId, set[str]] = {}
        for row in rows:
            changed_key = entry["stage"] == "sdtm" and row["ACTION"] == "MODIFY" and row["VARIABLE"] in SDTM_KEYS[row["DOMAIN"]]
            if changed_key:
                raise ValueError(f"{defect_id} changes {row['VARIABLE']}, part of the record key; score.py handles only USUBJID")
            if row["ROLE"] == "seeded":
                for _, domain, key in sdtm_record(row, names, domains):
                    records.setdefault((moved.get(row["RECORD_KEY"], row["USUBJID"]), domain, key), set())
        for row in rows:
            if row["ROLE"] == "derived":
                record = (moved.get(row["RECORD_KEY"], row["USUBJID"]), row["DOMAIN"], row["RECORD_KEY"])
                if record in records:  # another record that changed as a consequence gives no credit
                    records[record].add(row["VARIABLE"])
        defects[defect_id] = Defect(entry, rows, sdtm, records)
    return defects


# ---------------------------------------------------------------- matching
def queried_records(defect: Defect, usubjid: str, points: list[Point]) -> set[str]:
    """The logged records of a raw defect that a query asks about, on a variable of the catalog."""
    variables, found = set(catalog_variables(defect.entry)), set()
    for row in defect.log:
        if row["STAGE"] != "raw" or row["USUBJID"] != usubjid:
            continue
        keys = {row["RECORD_KEY"]}
        if row["ACTION"] == "MODIFY" and row["VARIABLE"] in RECORD_KEYS[row["DOMAIN"]]:
            parts = row["RECORD_KEY"].split("/")
            parts[RECORD_KEYS[row["DOMAIN"]].index(row["VARIABLE"])] = row["SEEDED_VALUE"]
            keys.add("/".join(parts))
        for p in points:
            if p.form != row["DOMAIN"]:
                continue
            if p.number is None:  # a missing page: the key of the query is the visit
                if row["ACTION"] == "DELETE" and p.key == row["RECORD_KEY"].split("/")[0]:
                    found.add(row["RECORD_KEY"])
            elif p.key in keys and p.name in variables | {"*"}:
                found.add(row["RECORD_KEY"])
    return found


def match_queries(defects: dict[str, Defect], queries: list[dict[str, str]]) -> list[dict[str, str]]:
    """Credit layer 1 and return the queries that match no defect."""
    unmatched = []
    for query in queries:
        points, matched = read_points(query["QUERIED_DATA"]), False
        for defect in defects.values():
            found = queried_records(defect, query["USUBJID"], points)
            if found:
                defect.query_rules.setdefault(query["RULE_ID"], set()).update(found)
                matched = True
        if not matched:
            unmatched.append(query)
    return unmatched


def new_findings(seeded: list[Finding], clean: list[Finding], no_credit: set[str], log: list[dict[str, str]]) -> list[Finding]:
    """The two filters: rules that can credit a defect, and findings that the clean baseline does not have."""
    baseline = {(f.rule, *f.record) for f in clean}
    # A USUBJID that a defect changed is compared under its clean value.
    clean_id = {(r["SEEDED_VALUE"], r["DOMAIN"], r["RECORD_KEY"]): r["USUBJID"] for r in log if r["VARIABLE"] == "USUBJID"}
    return [f for f in seeded if f.rule not in no_credit
            and (f.rule, clean_id.get(f.record, f.usubjid), f.domain, f.key) not in baseline]


def match_core(defects: dict[str, Defect], findings: list[Finding]) -> list[Finding]:
    """Credit layer 2 and return the findings that match no defect."""
    unmatched = []
    for f in findings:
        matched = False
        for defect in defects.values():
            if f.record not in defect.records:
                continue
            basis = f.basis(defect.names) or ("derived" if f.basis(defect.records[f.record]) else "")
            if basis:
                defect.core_rules.setdefault((f.rule, basis), set()).add(f.key)
                matched = True
        if not matched:
            unmatched.append(f)
    return unmatched


def in_listings(defect: Defect, listings: dict[str, list[dict[str, str]]]) -> str:
    """The review listings that hold a seeded record of the defect."""
    found = []
    for rule_id, rows in listings.items():
        held = {(row["USUBJID"], domain, "/".join(row[c] for c in columns))
                for row in rows for domain, columns in LISTING_KEYS[rule_id].items()}
        if held & set(defect.records):
            found.append(rule_id)
    return "; ".join(found) or "none"


# ---------------------------------------------------------------- results
def yes_no(value: bool) -> str:
    return "yes" if value else "no"


def matrix_row(defect_id: str, defect: Defect, listings: dict[str, list[dict[str, str]]]) -> dict[str, object]:
    entry, layer, strict = defect.entry, defect.layer(), defect.layer(STRICT)
    if layer == 1:
        rules, detected = sorted(defect.query_rules), set().union(*defect.query_rules.values())
    else:
        rules = [f"{rule} ({basis})" for rule, basis in sorted(defect.core_rules)]
        detected = set().union(*defect.core_rules.values())
    return {
        "DEFECT_ID": defect_id, "STAGE": entry["stage"], "DOMAIN": entry["domain"], "VARIABLE": entry["variable"],
        "USUBJID": defect.log[0]["USUBJID"], "DESCRIPTION": entry["description"], "EXPECTED_LAYER": entry["expected_layer"],
        "CONFIDENCE": entry["confidence"], "LAYER": layer, "LAYER_STRICT": strict,
        "AS_EXPECTED": yes_no(layer == entry["expected_layer"]), "AS_EXPECTED_STRICT": yes_no(strict == entry["expected_layer"]),
        "MATCH_BASIS": defect.basis if layer == 2 else "", "RULES": "; ".join(rules),
        "RECORDS_SEEDED": len({r["RECORD_KEY"] for r in defect.log if r["ROLE"] == "seeded"}), "RECORDS_DETECTED": len(detected),
        "IN_LISTING": in_listings(defect, listings) if 3 in (layer, strict) else "",
    }


def false_positives(defects: dict[str, Defect], queries: list[dict[str, str]], findings: list[Finding]) -> list[dict[str, str]]:
    detecting = {rule for d in defects.values() for rule in d.query_rules} | {rule for d in defects.values() for rule, _ in d.core_rules}
    carriers = {r["USUBJID"] for d in defects.values() for r in d.log} | {u for d in defects.values() for u, _, _ in d.records}
    rows = [{"SOURCE": "query", "RULE_ID": q["RULE_ID"], "USUBJID": q["USUBJID"], "DOMAIN": q["FORM"],
             "RECORD_KEY": q["RECORD_KEY"], "VARIABLES": q["FIELD"], "TEXT": q["QUERY_TEXT_EN"]} for q in queries]
    rows += [{"SOURCE": "CORE", "RULE_ID": f.rule, "USUBJID": f.usubjid, "DOMAIN": f.domain, "RECORD_KEY": f.key or "",
              "VARIABLES": "; ".join(f.variables), "TEXT": f.message} for f in findings]
    return [row | {"SAME_RULE_AS_MATCHED_DETECTION": yes_no(row["RULE_ID"] in detecting),
                   "SUBJECT_HAS_DEFECT": yes_no(row["USUBJID"] in carriers)} for row in rows]


def summary(matrix: list[dict[str, object]], wrong: list[dict[str, str]]) -> list[dict[str, object]]:
    def line(section: str, item: str, strict: int, inclusive: int) -> dict[str, object]:
        return {"SECTION": section, "ITEM": item, "STRICT": strict, "INCLUSIVE": inclusive}

    names = {1: "layer 1 (edit check query)", 2: "layer 2 (CORE finding)", 3: "reached layer 3"}
    rows = [line("defects", name, sum(r["LAYER_STRICT"] == n for r in matrix), sum(r["LAYER"] == n for r in matrix))
            for n, name in names.items()]
    rows.append(line("defects", "total", len(matrix), len(matrix)))
    rows.append(line("defects", "expected layer was right", sum(r["AS_EXPECTED_STRICT"] == "yes" for r in matrix),
                     sum(r["AS_EXPECTED"] == "yes" for r in matrix)))
    # False positives are the same in both counts.
    for source in ("query", "CORE"):
        mine = [r for r in wrong if r["SOURCE"] == source]
        rows.append(line("false positives", f"{source}: total", len(mine), len(mine)))
        rows += [line("false positives", f"{source}: {rule}", n, n) for rule, n in sorted(Counter(r["RULE_ID"] for r in mine).items())]
    return rows


def score(catalog: dict[str, dict], log: list[dict[str, str]], queries: list[dict[str, str]], clean: list[Finding],
          seeded: list[Finding], domains: dict[str, list[Row]], listings: dict[str, list[dict[str, str]]],
          no_credit: set[str], names: dict[tuple[str, str], set[str]]):
    """Return the detection matrix, the false positives and the summary."""
    defects = read_defects(catalog, log, names, domains)
    other_queries = match_queries(defects, queries)
    other_findings = match_core(defects, new_findings(seeded, clean, no_credit, log))
    matrix = [matrix_row(defect_id, defect, listings) for defect_id, defect in defects.items()]
    wrong = false_positives(defects, other_queries, other_findings)
    return matrix, wrong, summary(matrix, wrong)


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the seeded defects against the queries and the CORE findings.")
    parser.add_argument("--output", type=Path, default=Path("output"), help="folder with clean, seeded, queries, core, listings")
    parser.add_argument("--out", type=Path, default=Path("output/results"))
    args = parser.parse_args()
    datasets = {name: read_domains(args.output / name) for name in ("clean", "seeded")}
    core = {name: read_core(json.loads((args.output / "core" / f"{name}.json").read_text(encoding="utf-8")), rows)
            for name, rows in datasets.items()}
    listings = {rule_id: read_csv(args.output / "listings" / "seeded" / f"{rule_id}.csv") for rule_id in LISTING_KEYS}
    matrix, wrong, totals = score(
        load_catalog(), read_csv(args.output / "seeded" / "injection_log.csv"),
        read_csv(args.output / "queries" / "seeded" / "query_log.csv"), core["clean"], core["seeded"], datasets["seeded"],
        listings, rules_without_credit(), sdtm_names())
    write_csv(args.out / "detection_matrix.csv", MATRIX_COLUMNS, matrix)
    write_csv(args.out / "false_positives.csv", FALSE_POSITIVE_COLUMNS, wrong)
    write_csv(args.out / "summary.csv", SUMMARY_COLUMNS, totals)
    for row in totals:
        print(f"{row['SECTION']}: {row['ITEM']}: strict {row['STRICT']}, inclusive {row['INCLUSIVE']}")


if __name__ == "__main__":
    main()
