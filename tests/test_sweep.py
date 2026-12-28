"""The seed sweep injects as inject.py does, records what cannot be injected, and resumes. CORE is replaced by a stub."""

import json

import pytest

from sdtm_error_sim import inject, sweep
from sdtm_error_sim.edit_checks import Study, read_raw, run_checks
from sdtm_error_sim.generate_raw import DEFAULT_SEED, read_columns, write_csv
from sdtm_error_sim.sdtm.common import load, read_csv
from sdtm_error_sim.sdtm.run import write_study as write_sdtm
from sdtm_error_sim.site_responses import answer

CATALOG = inject.load_catalog()


def no_findings(datasets, report):
    report.parent.mkdir(parents=True, exist_ok=True)
    report.with_suffix(".json").write_text(json.dumps({"Issue_Details": []}), encoding="utf-8")


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    folder = tmp_path_factory.mktemp("sweep") / "main"
    return folder, sweep.prepare(DEFAULT_SEED, folder, CATALOG)


def test_main_seed_gives_the_same_data_and_log_as_the_main_run(prepared, study_dirs, tmp_path):
    folder, missing = prepared
    clean = read_raw(study_dirs["raw"])
    seeded, log = inject.inject_raw(clean, read_csv(study_dirs["randomization"]), CATALOG)
    queries, _ = run_checks(seeded)
    after = answer(seeded, clean, queries)[2]
    for form, columns in read_columns().items():
        write_csv(tmp_path / "raw" / f"{form}.csv", columns, after[form])
    write_sdtm(tmp_path / "raw", study_dirs["randomization"], tmp_path / "sdtm")
    domains = inject.read_domains(tmp_path / "sdtm")
    log += inject.inject_sdtm(domains, Study(clean), load(tmp_path / "raw", study_dirs["randomization"]).subjects, CATALOG)
    assert missing == {}
    assert read_csv(folder / "seeded" / "injection_log.csv") == log
    assert inject.read_domains(folder / "seeded") == domains


def test_defect_without_a_subject_leaves_the_other_targets(study_dirs):
    raw = read_raw(study_dirs["raw"])
    study = Study(raw)
    everything, none_missing = sweep.resolve(study, CATALOG)
    assert none_missing == {}
    # No subject belongs to site 999.
    impossible = {**CATALOG, "D17": {**CATALOG["D17"], "target": {**CATALOG["D17"]["target"], "site": "999"}}}
    found, missing = sweep.resolve(study, impossible)
    assert missing == {"D17": "no subject matches the target"}
    before_d17 = list(CATALOG)[:list(CATALOG).index("D17")]
    assert all(found[d] == everything[d] for d in before_d17)


def test_change_without_effect_is_recorded_and_its_subject_stays_used(study_dirs):
    raw = read_raw(study_dirs["raw"])
    subject = sweep.resolve(Study(raw), CATALOG)[0]["D20"].subject
    for row in raw["VS"]:
        if (row["SITEID"], row["SUBJID"], row["VISIT"], row["VSTESTCD"]) == (*subject, "V2", "DIABP"):
            row["VSORRES"] = "77"
    study, log, missing = Study(raw), inject.Log(CATALOG), {}
    targets, _ = sweep.resolve(study, CATALOG)
    sweep.inject_raw(study, raw, read_csv(study_dirs["randomization"]), targets, log, missing)
    assert missing == {"D20": "the change leaves the data as they were"}
    assert [d for d, t in targets.items() if t.subject == subject] == ["D20"]
    assert "D20" not in {row["DEFECT_ID"] for row in log.rows}
    assert {row["DEFECT_ID"] for row in log.rows} == {d for d, e in CATALOG.items() if e["stage"] == "raw"} - {"D20"}


def test_change_that_fails_halfway_stops_the_sweep():
    log = inject.Log(CATALOG)

    def change():
        log.add("D09", "U", "AEOUT", "1", "MODIFY", "a", "b")
        raise inject.InjectionError("D09: broken")

    with pytest.raises(RuntimeError):
        sweep.apply("D09", change, log, {})


def test_sweep_collects_every_defect_and_skips_finished_seeds(tmp_path, capsys):
    calls = []

    def stub(datasets, report):
        calls.append(report.name)
        no_findings(datasets, report)

    work, results = tmp_path / "work", tmp_path / "results"
    (work / str(DEFAULT_SEED)).mkdir(parents=True)  # an interrupted seed: a folder without sweep.csv
    (work / str(DEFAULT_SEED) / "old.txt").write_text("left over")
    sweep.sweep([DEFAULT_SEED], work, results, stub)
    assert calls == ["clean", "seeded"]
    assert not (work / str(DEFAULT_SEED) / "old.txt").exists()
    rows = read_csv(results / "sweep.csv")
    assert [row["DEFECT_ID"] for row in rows] == list(CATALOG)
    assert {row["INJECTED"] for row in rows} == {"yes"} and {row["LAYER"] for row in rows} == {"1", "3"}  # CORE found nothing
    sweep.sweep([DEFAULT_SEED], work, results, stub)
    assert calls == ["clean", "seeded"] and "already finished" in capsys.readouterr().out


def test_failing_seed_stops_the_sweep_without_results(tmp_path):
    def broken(datasets, report):
        raise OSError("CORE failed")

    with pytest.raises(OSError):
        sweep.sweep([DEFAULT_SEED], tmp_path / "work", tmp_path / "results", broken)
    assert not (tmp_path / "results").exists() and not (tmp_path / "work" / str(DEFAULT_SEED) / "sweep.csv").exists()
