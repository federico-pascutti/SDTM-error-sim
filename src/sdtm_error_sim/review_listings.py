"""Write the review listings of study/dvp.yaml (RL rules, layer 3) from the SDTM datasets.

python -m sdtm_error_sim.review_listings --sdtm output/clean --out output/listings/clean

The listings are for a person to read. This module selects and arranges records; it gives no opinion about them.
"""

import argparse
import json
import operator
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

from sdtm_error_sim.dates import month_before
from sdtm_error_sim.edit_checks import load_dvp, load_thresholds
from sdtm_error_sim.generate_raw import write_csv

DOMAINS = ("DM", "VS", "CM", "AE", "MH")
LAST_VISITS = ("WEEK 4", "EARLY TERMINATION")
COMPARE = {">=": operator.ge, "<": operator.lt}

COLUMNS = {
    "RL001": ["USUBJID", "VISIT", "VSDTC", "VSTESTCD", "VSSTRESN", "VSSTRESU"],
    "RL002": ["USUBJID", "V1_DATE", "LAST_VISIT_DATE", "CMSPID", "CMTRT", "CMINDC", "CMDOSE", "CMDOSTXT", "CMDOSU",
              "CMDOSFRQ", "CMROUTE", "CMSTDTC", "CMENDTC", "CMENRTPT"],
    "RL003": ["USUBJID", "AESPID", "AETERM", "AEDECOD", "AESEV", "AESER", "AEREL", "AESTDTC", "AEENDTC"],
    "RL004": ["USUBJID", "MHSPID", "MHTERM", "MHSTDTC", "MHENDTC", "AESPID", "AETERM", "AESTDTC"],
}
INDEX_COLUMNS = ["RULE_ID", "ROWS", "CONDITION", "SOURCE"]
Row = dict[str, object]
Sdtm = dict[str, list[Row]]


def read_sdtm(folder: Path) -> Sdtm:
    data = {}
    for domain in DOMAINS:
        document = json.loads((folder / f"{domain.lower()}.json").read_text(encoding="ascii"))
        names = [column["name"] for column in document["columns"]]
        data[domain] = [dict(zip(names, row)) for row in document["rows"]]
    return data


def possible_dates(iso: str | None) -> tuple[date, date]:
    """First and last calendar day that an ISO 8601 date can mean; a null date can be any day."""
    if not iso:
        return date.min, date.max
    parts = [int(part) for part in iso.split("-")]
    if len(parts) == 3:
        return date(*parts), date(*parts)
    if len(parts) == 2:
        first = date(*parts, 1)
        return first, (first + timedelta(days=31)).replace(day=1) - timedelta(days=1)
    return date(parts[0], 1, 1), date(parts[0], 12, 31)


def rl001(sdtm: Sdtm) -> list[Row]:
    limits = []
    for row in load_thresholds("B"):
        sign, value = row["Listed when"].split()
        limits.append((row["VSTESTCD"], COMPARE[sign], float(value)))
    return [r for r in sdtm["VS"] if r["VSSTRESN"] is not None
            and any(r["VSTESTCD"] == test and compare(r["VSSTRESN"], limit) for test, compare, limit in limits)]


def rl002(sdtm: Sdtm) -> list[Row]:
    first_visit: dict[object, str] = {}
    last_visit: dict[object, str] = {}
    for r in sdtm["VS"]:
        subject, day = r["USUBJID"], r["VSDTC"]
        if day and r["VISIT"] == "SCREENING":
            first_visit[subject] = min(day, first_visit.get(subject, day))
        if day and r["VISIT"] in LAST_VISITS:
            last_visit[subject] = max(day, last_visit.get(subject, day))
    participation = {r["USUBJID"]: r["RFPENDTC"] for r in sdtm["DM"]}
    listed = []
    for r in sdtm["CM"]:
        subject = r["USUBJID"]
        v1, last = first_visit.get(subject), last_visit.get(subject) or participation.get(subject)
        # A period limit that is not known excludes nothing.
        opens = month_before(possible_dates(v1)[0]) if v1 else date.min
        closes = possible_dates(last)[1]
        earliest_start, latest_end = possible_dates(r["CMSTDTC"])[0], possible_dates(r["CMENDTC"])[1]
        if earliest_start <= closes and latest_end >= opens:
            listed.append(r | {"V1_DATE": v1, "LAST_VISIT_DATE": last})
    return listed


def rl003(sdtm: Sdtm) -> list[Row]:
    return sdtm["AE"]


def rl004(sdtm: Sdtm) -> list[Row]:
    return [{name: (h if name.startswith("MH") else e)[name] for name in COLUMNS["RL004"]}
            for h in sdtm["MH"] for e in sdtm["AE"] if h["USUBJID"] == e["USUBJID"]]


LISTINGS: dict[str, Callable[[Sdtm], list[Row]]] = {"RL001": rl001, "RL002": rl002, "RL003": rl003, "RL004": rl004}


def shown(value: object) -> object:
    """A whole number without decimals (400, not 400.0), as the site entered it."""
    return int(value) if isinstance(value, float) and value.is_integer() else value


def make_listings(sdtm: Sdtm) -> dict[str, list[Row]]:
    """The rows of each listing, with only its columns."""
    return {rule_id: [{name: shown(row[name]) for name in COLUMNS[rule_id]} for row in listing(sdtm)]
            for rule_id, listing in LISTINGS.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the review listings from the SDTM datasets.")
    parser.add_argument("--sdtm", type=Path, default=Path("output/clean"))
    parser.add_argument("--out", type=Path, default=Path("output/listings/clean"))
    args = parser.parse_args()
    rules = {rule_id: rule for rule_id, rule in load_dvp().items() if rule["action"] == "listing"}
    if set(rules) != set(LISTINGS):
        raise ValueError(f"rules and listings do not match: {sorted(set(rules) ^ set(LISTINGS))}")
    listings = make_listings(read_sdtm(args.sdtm))
    index = []
    for rule_id, rule in rules.items():
        write_csv(args.out / f"{rule_id}.csv", COLUMNS[rule_id], listings[rule_id])
        index.append({"RULE_ID": rule_id, "ROWS": len(listings[rule_id]), "CONDITION": rule["condition"].strip(),
                      "SOURCE": rule["source"]})
        print(f"{rule_id}: {len(listings[rule_id])} rows")
    write_csv(args.out / "index.csv", INDEX_COLUMNS, index)


if __name__ == "__main__":
    main()
