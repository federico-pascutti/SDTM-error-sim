"""Fill the generated tables of the result pages from the files in output/results/.

python -m sdtm_error_sim.report results      docs/results.md and README.md, from the main run
python -m sdtm_error_sim.report robustness   docs/robustness.md, from the seed sweep

A page marks each table with <!-- begin:NAME --> and <!-- end:NAME -->. Only the text between the markers is written; the prose
is left alone and holds no result counts, so it cannot disagree with the tables.
"""

import argparse
import re
from collections import Counter
from pathlib import Path

from sdtm_error_sim.sdtm.common import read_csv

ROOT = Path(__file__).resolve().parents[2]
BLOCK = re.compile(r"(<!-- begin:([\w-]+) -->\n).*?(<!-- end:\2 -->)", re.DOTALL)
Table = list[dict[str, str]]


def markdown(header: list[str], rows: list[list[object]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "".join("| " + " | ".join(str(cell).replace("|", "\\|") for cell in line) + " |\n" for line in lines)


def fill(text: str, blocks: dict[str, str]) -> str:
    """Replace the content of every marked block. An unknown name, or a page without blocks, is an error."""
    filled, found = BLOCK.subn(lambda m: f"{m[1]}\n{blocks[m[2]]}\n{m[3]}", text)
    if not found or found != text.count("<!-- begin:"):
        raise ValueError("the page has no blocks, or a block without its end marker")
    return filled


# ---------------------------------------------------------------- main run
def layer_text(row: dict[str, str]) -> str:
    """The layer, with both counts when they differ."""
    strict, inclusive = row["LAYER_STRICT"], row["LAYER"]
    return inclusive if strict == inclusive else f"{strict} strict, {inclusive} inclusive"


def summary_table(summary: Table) -> str:
    return markdown(["Seeded defects", "Strict", "Inclusive"],
                    [[r["ITEM"], r["STRICT"], r["INCLUSIVE"]] for r in summary if r["SECTION"] == "defects"])


def matrix_table(matrix: Table) -> str:
    return markdown(
        ["Defect", "Error", "Made by", "Domain", "Expected layer", "Layer", "Detected by", "In review listing"],
        [[r["DEFECT_ID"], r["DESCRIPTION"], {"raw": "site", "sdtm": "programming"}[r["STAGE"]], r["DOMAIN"], r["EXPECTED_LAYER"],
          layer_text(r), r["RULES"] or "-", r["IN_LISTING"] or "-"] for r in sorted(matrix, key=lambda r: r["DEFECT_ID"])])


def surprises_table(matrix: Table) -> str:
    return markdown(
        ["Defect", "Error", "Expected layer", "Confidence", "Layer", "Detected by"],
        [[r["DEFECT_ID"], r["DESCRIPTION"], r["EXPECTED_LAYER"], r["CONFIDENCE"], layer_text(r), r["RULES"] or "-"]
         for r in sorted(matrix, key=lambda r: r["DEFECT_ID"]) if "no" in (r["AS_EXPECTED"], r["AS_EXPECTED_STRICT"])])


def not_in_any_listing_table(matrix: Table) -> str:
    """The defects that reached layer 3 and that no review listing shows. IN_LISTING is empty for the other layers."""
    rows = [[r["DEFECT_ID"], r["DESCRIPTION"], r["DOMAIN"], layer_text(r)]
            for r in sorted(matrix, key=lambda r: r["DEFECT_ID"]) if r["IN_LISTING"] == "none"]
    return markdown(["Defect", "Error", "Domain", "Layer"], rows) if rows else "None.\n"


def case_table(row: dict[str, str]) -> str:
    return markdown(["Subject", "Domain", "Variable", "Expected layer", "Layer", "Detected by"],
                    [[row["USUBJID"], row["DOMAIN"], row["VARIABLE"], row["EXPECTED_LAYER"], layer_text(row), row["RULES"] or "-"]])


def false_positive_table(wrong: Table) -> str:
    if not wrong:
        return "None.\n"
    count = Counter((r["SOURCE"], r["RULE_ID"], r["TEXT"]) for r in wrong)
    carriers = Counter((r["SOURCE"], r["RULE_ID"], r["TEXT"]) for r in wrong if r["SUBJECT_HAS_DEFECT"] == "yes")
    return markdown(["Source", "Rule", "Message", "Findings", "On a subject that has a seeded defect"],
                    [[*key, n, carriers[key]] for key, n in sorted(count.items())])


def result_blocks(results: Path) -> dict[str, str]:
    matrix, summary, wrong = (read_csv(results / f"{name}.csv") for name in ("detection_matrix", "summary", "false_positives"))
    blocks = {
        "summary": summary_table(summary), "matrix": matrix_table(matrix), "surprises": surprises_table(matrix),
        "not-in-any-listing": not_in_any_listing_table(matrix),
        "false-positives": false_positive_table(wrong),
        "false-positive-totals": markdown(["False positives", "Findings"], [
            [r["ITEM"], r["INCLUSIVE"]] for r in summary if r["SECTION"] == "false positives" and r["ITEM"].endswith(": total")]),
    }
    return blocks | {f"case-{r['DEFECT_ID']}": case_table(r) for r in matrix}


# ---------------------------------------------------------------- seed sweep
def robustness_table(sweep: Table, matrix: Table) -> str:
    """Per defect: in how many seeds each layer got the credit, always out of the seeds where the defect was injected."""
    seeds, rows = len({r["SEED"] for r in sweep}), []
    for main in sorted(matrix, key=lambda r: r["DEFECT_ID"]):
        injected = [r for r in sweep if r["DEFECT_ID"] == main["DEFECT_ID"] and r["INJECTED"] == "yes"]

        def count(column: str, layer: str) -> str:
            return f"{sum(r[column] == layer for r in injected)} of {len(injected)}"

        rows.append([main["DEFECT_ID"], main["DESCRIPTION"], f"{len(injected)} of {seeds} seeds", main["EXPECTED_LAYER"], layer_text(main),
                     count("LAYER", "1"), count("LAYER_STRICT", "2"), count("LAYER", "2"), count("LAYER_STRICT", "3"), count("LAYER", "3")])
    return markdown(["Defect", "Error", "Injected in", "Expected layer", "Main run", "Layer 1", "Layer 2 strict", "Layer 2 inclusive",
                     "Layer 3 strict", "Layer 3 inclusive"], rows)


def not_injected_table(sweep: Table) -> str:
    seeds, missing = len({r["SEED"] for r in sweep}), {}
    for r in sweep:
        if r["INJECTED"] == "no":
            missing.setdefault((r["DEFECT_ID"], r["REASON"]), []).append(r["SEED"])
    if not missing:
        return "Every defect was injected in every seed.\n"
    return markdown(["Defect", "Reason", "Not injected in", "Seeds"],
                    [[*key, f"{len(found)} of {seeds} seeds", ", ".join(found)] for key, found in sorted(missing.items())])


def seed_table(sweep: Table, wrong: Table) -> str:
    rules = sorted({(r["SOURCE"], r["RULE_ID"]) for r in wrong})
    rows = []
    for seed in dict.fromkeys(r["SEED"] for r in sweep):
        mine = [r for r in sweep if r["SEED"] == seed]
        injected = [r for r in mine if r["INJECTED"] == "yes"]
        found = Counter((r["SOURCE"], r["RULE_ID"]) for r in wrong if r["SEED"] == seed)
        rows.append([seed, f"{len(injected)} of {len(mine)}",
                     *(f"{sum(r[column] == layer for r in injected)} of {len(injected)}"
                       for column, layer in (("LAYER", "1"), ("LAYER_STRICT", "2"), ("LAYER", "2"))),
                     sum(found.values()), *(found[rule] for rule in rules)])
    return markdown(["Seed", "Defects injected", "Layer 1", "Layer 2 strict", "Layer 2 inclusive", "False positives",
                     *(f"{source} {rule}" for source, rule in rules)], rows)


def robustness_blocks(results: Path) -> dict[str, str]:
    sweep, wrong = read_csv(results / "sweep.csv"), read_csv(results / "sweep_false_positives.csv")
    return {"robustness": robustness_table(sweep, read_csv(results / "detection_matrix.csv")),
            "not-injected": not_injected_table(sweep), "seeds": seed_table(sweep, wrong)}


# ---------------------------------------------------------------- run
PAGES = {"results": (result_blocks, ("docs/results.md", "README.md")), "robustness": (robustness_blocks, ("docs/robustness.md",))}


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill the generated tables of the result pages.")
    parser.add_argument("report", choices=PAGES)
    parser.add_argument("--results", type=Path, default=ROOT / "output" / "results")
    parser.add_argument("--root", type=Path, default=ROOT, help="folder that holds the pages")
    args = parser.parse_args()
    make_blocks, pages = PAGES[args.report]
    blocks = make_blocks(args.results)
    for page in pages:
        path = args.root / page
        path.write_text(fill(path.read_text(encoding="utf-8"), blocks), encoding="utf-8")
        print(f"tables written: {page}")


if __name__ == "__main__":
    main()
