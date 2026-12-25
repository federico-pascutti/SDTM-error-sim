"""Answer and close every open query, correct the queried data and write the audit trail.

python -m sdtm_error_sim.site_responses --raw data/raw/clean --source data/raw/clean --queries output/queries/clean

The clean raw data are the source documents of the site. For each query the site compares only the data points of the query
with them. If they differ it restores the value, deletes the record that does not exist in the source or enters the missing
one. Any other query is answered "confirmed, no change". Errors that no query asked about stay in the data.
Every query is compared before any change is applied, and the edit checks do not run again.
"""

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from sdtm_error_sim import assumptions as sim
from sdtm_error_sim.edit_checks import FORMS, QUERY_COLUMNS, RECORD_KEYS, Point, RawRow, read_points, read_raw, record_key
from sdtm_error_sim.generate_raw import read_columns, write_csv
from sdtm_error_sim.sdtm.common import read_csv

CORRECTED = (
    "Dato verificado con el documento fuente y corregido.",
    "Checked against the source document and corrected.",
)
CONFIRMED = (
    "Dato verificado con el documento fuente. Se confirma, sin cambios.",
    "Checked against the source document. Confirmed, no change.",
)
REASON = "Correction against the source document after a data query"

LOG_COLUMNS = QUERY_COLUMNS + ["RESPONSE_ES", "RESPONSE_EN", "ANSWERED_BY", "ANSWERED_DATE", "CLOSED_DATE"]
AUDIT_COLUMNS = [
    "AUDIT_ID", "CHANGED_BY", "CHANGED_DATE", "SITEID", "SUBJID", "FORM", "VISIT", "RECORD_KEY", "FIELD", "ACTION",
    "OLD_VALUE", "NEW_VALUE", "REASON", "QUERY_IDS",
]


@dataclass
class Match:
    """How the rows of one form correspond to the source: row positions, starting at 0."""

    source_of: dict[int, int] = field(default_factory=dict)  # data row -> source row
    not_in_source: set[int] = field(default_factory=set)  # data rows
    missing: set[int] = field(default_factory=set)  # source rows


def differences(a: RawRow, b: RawRow) -> list[str]:
    return [name for name in a if a[name] != b[name]]


def match_form(form: str, data: list[RawRow], source: list[RawRow]) -> Match:
    """Match records by key. A record whose only error is one key field is still matched with its source."""
    keys = ("SITEID", "SUBJID", *RECORD_KEYS[form])
    by_key: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for s, row in enumerate(source):
        by_key[tuple(row[k] for k in keys)].append(s)
    candidates: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for d, row in enumerate(data):
        candidates[tuple(row[k] for k in keys)].append(d)
    result = Match(missing=set(range(len(source))))
    for key, rows in candidates.items():
        # With more rows than the source has, the closest ones match and the others are extra.
        pairs = sorted((len(differences(data[d], source[s])), d, s) for d in rows for s in by_key.get(key, []))
        for _, d, s in pairs:
            if d not in result.source_of and s in result.missing:
                result.source_of[d] = s
                result.missing.discard(s)
    for d, row in enumerate(data):
        if d in result.source_of:
            continue
        for s in sorted(result.missing):
            changed = differences(row, source[s])
            if len(changed) == 1 and changed[0] in keys:
                result.source_of[d] = s
                result.missing.discard(s)
                break
        else:
            result.not_in_source.add(d)
    return result


def asked_for(point: Point, row: RawRow) -> bool:
    """Whether a source row is one of the records that a missing-record query asks for."""
    if point.form == "DS":
        return row["DSDECOD"] in point.key.split("/")
    return row["VISIT"] == point.key


# A change: (form, action, data row or source row, field); field "" for a whole record.
Change = tuple[str, str, int, str]


def changes_for(point: Point, subject: tuple[str, str], raw: dict, source: dict, match: Match) -> list[Change]:
    data, truth = raw[point.form], source[point.form]
    if point.number is None:
        found: list[Change] = []
        for s, row in enumerate(truth):
            if (row["SITEID"], row["SUBJID"]) == subject and asked_for(point, row) and s in match.missing:
                found.append((point.form, "INSERT", s, ""))
        for d, s in match.source_of.items():
            row = truth[s]
            if (row["SITEID"], row["SUBJID"]) == subject and asked_for(point, row) and not asked_for(point, data[d]):
                found += [(point.form, "MODIFY", d, "VISIT" if point.form != "DS" else "DSDECOD")]
        return found
    d = point.number - 1
    if d in match.not_in_source:
        return [(point.form, "DELETE", d, "")]
    changed = differences(data[d], truth[match.source_of[d]])
    return [(point.form, "MODIFY", d, name) for name in changed if point.name in ("*", name)]


def corrected_rows(data: list[RawRow], source: list[RawRow], match: Match, changes: list[Change]) -> list[RawRow]:
    """Apply the changes of one form; a record that is entered goes where the source has it."""
    deleted = {n for _, action, n, _ in changes if action == "DELETE"}
    rows = [dict(row) for row in data]
    for _, action, d, name in changes:
        if action == "MODIFY":
            rows[d][name] = source[match.source_of[d]][name]
    kept = [(match.source_of.get(d), row) for d, row in enumerate(rows) if d not in deleted]
    for s in sorted(n for _, action, n, _ in changes if action == "INSERT"):
        before = [i for i, (other, _) in enumerate(kept) if other is not None and other < s]
        kept.insert(before[-1] + 1 if before else 0, (s, dict(source[s])))
    return [row for _, row in kept]


def answer(raw: dict[str, list[RawRow]], source: dict[str, list[RawRow]], queries: list[RawRow]):
    """Return the closed query log, the audit trail and the raw data after the corrections."""
    matches = {form: match_form(form, raw[form], source[form]) for form in FORMS}
    asked: dict[Change, list[str]] = {}  # each change once, with every query that led to it
    log = []
    for query in queries:
        subject = (query["SITEID"], query["SUBJID"])
        changes = [change for point in read_points(query["QUERIED_DATA"]) + read_points(query["SUPPORTING_DATA"])
                   for change in changes_for(point, subject, raw, source, matches[point.form])]
        for change in dict.fromkeys(changes):
            asked.setdefault(change, []).append(query["QUERY_ID"])
        text = CORRECTED if changes else CONFIRMED
        log.append(query | {
            "STATUS": "CLOSED", "RESPONSE_ES": text[0], "RESPONSE_EN": text[1],
            "ANSWERED_BY": sim.QUERY_ANSWERED_BY.format(site=query["SITEID"]),
            "ANSWERED_DATE": sim.QUERY_ANSWERED_DATE, "CLOSED_DATE": sim.QUERY_ANSWERED_DATE,
        })

    audit = []
    for (form, action, n, name), query_ids in asked.items():
        old = {} if action == "INSERT" else raw[form][n]
        new = {"INSERT": lambda: source[form][n], "DELETE": lambda: {},
               "MODIFY": lambda: source[form][matches[form].source_of[n]]}[action]()
        row = old or new
        for changed in [name] if name else list(row):
            audit.append({
                "AUDIT_ID": f"A{len(audit) + 1:05d}", "CHANGED_BY": sim.QUERY_ANSWERED_BY.format(site=row["SITEID"]),
                "CHANGED_DATE": sim.QUERY_ANSWERED_DATE, "SITEID": row["SITEID"], "SUBJID": row["SUBJID"], "FORM": form,
                "VISIT": row.get("VISIT", ""), "RECORD_KEY": record_key(form, row), "FIELD": changed, "ACTION": action,
                "OLD_VALUE": old.get(changed, ""), "NEW_VALUE": new.get(changed, ""), "REASON": REASON,
                "QUERY_IDS": "; ".join(query_ids),
            })
    after = {form: corrected_rows(raw[form], source[form], matches[form], [c for c in asked if c[0] == form])
             for form in FORMS}
    return log, audit, after


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer the open queries and write the corrected raw data.")
    parser.add_argument("--raw", type=Path, default=Path("data/raw/clean"), help="raw data that were checked")
    parser.add_argument("--source", type=Path, default=Path("data/raw/clean"), help="clean raw data (source documents)")
    parser.add_argument("--queries", type=Path, default=Path("output/queries/clean"), help="folder with queries_open.csv")
    args = parser.parse_args()
    log, audit, after = answer(read_raw(args.raw), read_raw(args.source), read_csv(args.queries / "queries_open.csv"))
    write_csv(args.queries / "query_log.csv", LOG_COLUMNS, log)
    write_csv(args.queries / "audit_trail.csv", AUDIT_COLUMNS, audit)
    for form, columns in read_columns().items():
        write_csv(args.queries / "post_query_raw" / f"{form}.csv", columns, after[form])
    changed = sum(row["RESPONSE_EN"] == CORRECTED[1] for row in log)
    print(f"{len(log)} queries closed: {changed} corrected, {len(log) - changed} confirmed with no change")


if __name__ == "__main__":
    main()
