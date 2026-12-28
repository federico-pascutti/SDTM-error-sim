"""Repeat the whole experiment for a list of seeds: python -m sdtm_error_sim.sweep --seeds 1 2 3

Each seed works in its own folder, output/sweep/<seed>/, so the main run is never touched. A seed is finished when its sweep.csv
exists, which is written last: a second run skips finished seeds and repeats an interrupted one from its start. When all seeds
are finished, the results go to output/results/. The readings are in docs/scoring_readings.md, section "Seed sweep".
"""

import argparse
import json
import shutil
import subprocess
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from time import monotonic

from sdtm_error_sim import inject, score
from sdtm_error_sim.edit_checks import QUERY_COLUMNS, Study, read_raw, run_checks
from sdtm_error_sim.generate_raw import read_columns, write_csv
from sdtm_error_sim.generate_raw import write_study as write_raw
from sdtm_error_sim.review_listings import COLUMNS, make_listings, read_sdtm
from sdtm_error_sim.sdtm import spec
from sdtm_error_sim.sdtm.common import load, read_csv
from sdtm_error_sim.sdtm.run import write_study as write_sdtm
from sdtm_error_sim.sdtm.write import write_domain
from sdtm_error_sim.site_responses import LOG_COLUMNS, answer

CORE_DIR = Path(__file__).resolve().parents[2] / "tools" / "core" / "core"
NO_SUBJECT = "no subject matches the target"
SWEEP_COLUMNS = ["SEED", "DEFECT_ID", "INJECTED", "REASON", "LAYER", "LAYER_STRICT", "MATCH_BASIS", "RULES"]
WRONG_COLUMNS = ["SEED", *score.FALSE_POSITIVE_COLUMNS]
Catalog = dict[str, dict]


def core(datasets: Path, report: Path) -> None:
    """Run CDISC CORE with the options of `make core`. It must run from its own folder, with absolute paths."""
    report.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["./core", "validate", "-s", "sdtmig", "-v", "3-4", "-ct", "sdtmct-2026-09-25", "-d", str(datasets.resolve()),
                    "-ft", "xpt", "-of", "json", "-o", str(report.resolve()), "-p", "disabled"], cwd=CORE_DIR, check=True)


# ---------------------------------------------------------------- injection that records what cannot be injected
def resolve(study: Study, catalog: Catalog) -> tuple[dict[str, inject.Target], dict[str, str]]:
    """The targets as inject.py resolves them, and the defects that have none."""
    found, missing = {}, {}
    for defect_id in sorted(catalog, key=lambda d: d not in inject.FIRST):
        wanted = {d: entry for d, entry in catalog.items() if d in found or d == defect_id}
        try:
            found = inject.resolve(study, wanted)
        except inject.InjectionError:
            missing[defect_id] = NO_SUBJECT
    return found, missing


def apply(defect_id: str, change: Callable[[], None], log: inject.Log, missing: dict[str, str]) -> None:
    """Make one change. One that cannot be made, or has no effect, is recorded; its subject stays used."""
    before = len(log.rows)
    try:
        change()
        log.check_effect(defect_id)
    except inject.InjectionError as error:
        if len(log.rows) != before:
            raise RuntimeError(f"{defect_id} failed after changing part of the data") from error
        missing[defect_id] = str(error).removeprefix(f"{defect_id}: ")


def inject_raw(study: Study, raw: dict, randomization: list[dict[str, str]], targets: dict[str, inject.Target], log: inject.Log,
               missing: dict[str, str]) -> dict[str, list[dict[str, str]]]:
    seeded = {form: [dict(row) for row in rows] for form, rows in raw.items()}
    for defect_id, target in targets.items():
        if log.catalog[defect_id]["stage"] == "raw":
            edit = inject.RawEdit(defect_id, target, study, seeded, randomization, log)
            apply(defect_id, lambda: inject.RAW[defect_id](edit), log, missing)
    return seeded


def inject_sdtm(domains: dict, subjects: dict, targets: dict[str, inject.Target], log: inject.Log, missing: dict[str, str]) -> None:
    for defect_id, target in targets.items():
        if log.catalog[defect_id]["stage"] == "sdtm":
            subject = subjects["-".join((inject.STUDYID, *target.subject))]
            edit = inject.SdtmEdit(defect_id, target, domains, subject, log)
            apply(defect_id, lambda: inject.SDTM[defect_id](edit), log, missing)


# ---------------------------------------------------------------- one seed
def prepare(seed: int, folder: Path, catalog: Catalog) -> dict[str, str]:
    """Everything up to CORE: the clean and the seeded SDTM data, the logs and the listings. Return what was not injected."""
    write_raw(folder / "raw", seed)
    clean, randomization = folder / "raw" / "clean", folder / "raw" / "randomization_list.csv"
    write_sdtm(clean, randomization, folder / "clean")

    raw = read_raw(clean)
    study, log = Study(raw), inject.Log(catalog)
    targets, missing = resolve(study, catalog)
    seeded = inject_raw(study, raw, read_csv(randomization), targets, log, missing)
    columns = read_columns()
    for form in columns:
        write_csv(folder / "raw" / "seeded" / f"{form}.csv", columns[form], seeded[form])

    queries, _ = run_checks(read_raw(folder / "raw" / "seeded"))
    write_csv(folder / "queries" / "queries_open.csv", QUERY_COLUMNS, queries)
    answers, _, after = answer(read_raw(folder / "raw" / "seeded"), read_raw(clean), read_csv(folder / "queries" / "queries_open.csv"))
    write_csv(folder / "queries" / "query_log.csv", LOG_COLUMNS, answers)
    post_query = folder / "queries" / "post_query_raw"
    for form in columns:
        write_csv(post_query / f"{form}.csv", columns[form], after[form])

    write_sdtm(post_query, randomization, folder / "seeded")
    domains = inject.read_domains(folder / "seeded")
    inject_sdtm(domains, load(post_query, randomization).subjects, targets, log, missing)
    for name in sorted({row["DOMAIN"] for row in log.rows if row["STAGE"] == "sdtm"}):
        write_domain(spec.load()[name], domains[name], folder / "seeded")
    write_csv(folder / "seeded" / "injection_log.csv", inject.LOG_COLUMNS, log.rows)
    for rule_id, rows in make_listings(read_sdtm(folder / "seeded")).items():
        write_csv(folder / "listings" / f"{rule_id}.csv", COLUMNS[rule_id], rows)
    return missing


def score_seed(folder: Path, catalog: Catalog) -> tuple[list[dict], list[dict]]:
    """The detection matrix and the false positives, from the same function as the main run."""
    domains = {name: inject.read_domains(folder / name) for name in ("clean", "seeded")}
    findings = {name: score.read_core(json.loads((folder / "core" / f"{name}.json").read_text(encoding="utf-8")), rows)
                for name, rows in domains.items()}
    listings = {rule_id: read_csv(folder / "listings" / f"{rule_id}.csv") for rule_id in score.LISTING_KEYS}
    matrix, wrong, _ = score.score(
        catalog, read_csv(folder / "seeded" / "injection_log.csv"), read_csv(folder / "queries" / "query_log.csv"),
        findings["clean"], findings["seeded"], domains["seeded"], listings, score.rules_without_credit(), score.sdtm_names())
    return matrix, wrong


def run_seed(seed: int, folder: Path, catalog: Catalog, run_core: Callable[[Path, Path], None] = core) -> None:
    if folder.exists():
        shutil.rmtree(folder)
    missing = prepare(seed, folder, catalog)
    for name in ("clean", "seeded"):
        run_core(folder / name, folder / "core" / name)
    matrix, wrong = score_seed(folder, {d: entry for d, entry in catalog.items() if d not in missing})
    scored = {row["DEFECT_ID"]: row for row in matrix}
    rows = [{"SEED": seed, "DEFECT_ID": d, "INJECTED": "no", "REASON": missing[d]} if d in missing else
            {"SEED": seed, "INJECTED": "yes", **{name: scored[d][name] for name in SWEEP_COLUMNS if name in scored[d]}}
            for d in catalog]
    write_csv(folder / "false_positives.csv", WRONG_COLUMNS, [{"SEED": seed, **row} for row in wrong])
    partial = folder / "sweep.csv.partial"
    write_csv(partial, SWEEP_COLUMNS, rows)
    partial.replace(folder / "sweep.csv")  # in one step: the file marks the seed as finished


# ---------------------------------------------------------------- run
def sweep(seeds: list[int], work: Path, results: Path, run_core: Callable[[Path, Path], None] = core) -> None:
    catalog = inject.load_catalog()
    for number, seed in enumerate(seeds, 1):
        folder, start = work / str(seed), monotonic()
        if (folder / "sweep.csv").exists():
            print(f"[{number}/{len(seeds)}] seed {seed}: already finished, skipped", flush=True)
            continue
        print(f"[{number}/{len(seeds)}] seed {seed}: running", flush=True)
        try:
            run_seed(seed, folder, catalog, run_core)
        except Exception:
            print(f"seed {seed} FAILED; the sweep stops here and no seed is skipped", flush=True)
            raise
        print(f"[{number}/{len(seeds)}] seed {seed}: finished in {timedelta(seconds=round(monotonic() - start))}", flush=True)
    for name, columns, target in (("sweep.csv", SWEEP_COLUMNS, "sweep.csv"),
                                  ("false_positives.csv", WRONG_COLUMNS, "sweep_false_positives.csv")):
        write_csv(results / target, columns, [row for seed in seeds for row in read_csv(work / str(seed) / name)])
    print(f"SWEEP FINISHED: {len(seeds)} seeds, results in {results}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Repeat the experiment for a list of seeds.")
    parser.add_argument("--seeds", type=int, nargs="+", required=True)
    parser.add_argument("--work", type=Path, default=Path("output/sweep"))
    parser.add_argument("--results", type=Path, default=Path("output/results"))
    args = parser.parse_args()
    sweep(args.seeds, args.work, args.results)


if __name__ == "__main__":
    main()
