"""The result pages: tables come only from the CSV files, and the committed pages match the committed results."""

import re

import pytest

from sdtm_error_sim import report

ROOT = report.ROOT
MATRIX = [
    {"DEFECT_ID": "D02", "STAGE": "sdtm", "DOMAIN": "AE", "VARIABLE": "AESEQ", "USUBJID": "U2", "DESCRIPTION": "Second.",
     "EXPECTED_LAYER": "2", "CONFIDENCE": "low", "LAYER": "2", "LAYER_STRICT": "3", "AS_EXPECTED": "yes", "AS_EXPECTED_STRICT": "no",
     "RULES": "CORE-1 (derived)", "IN_LISTING": "RL003"},
    {"DEFECT_ID": "D01", "STAGE": "raw", "DOMAIN": "VS", "VARIABLE": "VSORRES", "USUBJID": "U1", "DESCRIPTION": "First | one.",
     "EXPECTED_LAYER": "1", "CONFIDENCE": "high", "LAYER": "1", "LAYER_STRICT": "1", "AS_EXPECTED": "yes", "AS_EXPECTED_STRICT": "yes",
     "RULES": "EC020", "IN_LISTING": ""},
]


def result(seed, defect, layer="", strict="", reason=""):
    return {"SEED": seed, "DEFECT_ID": defect, "INJECTED": "no" if reason else "yes", "REASON": reason, "LAYER": layer,
            "LAYER_STRICT": strict}


SWEEP = [result("1", "D01", "1", "1"), result("1", "D02", "2", "3"),
         result("2", "D01", "1", "1"), result("2", "D02", reason="no subject"),
         result("3", "D01", "3", "3"), result("3", "D02", "2", "2")]


def test_fill_changes_only_the_marked_text():
    text = "before\n<!-- begin:a -->\nold\n<!-- end:a -->\nafter\n"
    once = report.fill(text, {"a": "| new |\n"})
    assert once == "before\n<!-- begin:a -->\n\n| new |\n\n<!-- end:a -->\nafter\n"
    assert report.fill(once, {"a": "| new |\n"}) == once


@pytest.mark.parametrize("text", ["no blocks", "<!-- begin:a -->\nold\n"])
def test_a_page_without_complete_blocks_is_an_error(text):
    with pytest.raises(ValueError):
        report.fill(text, {"a": "x"})


def test_an_unknown_block_is_an_error():
    with pytest.raises(KeyError):
        report.fill("<!-- begin:b -->\n<!-- end:b -->\n", {"a": "x"})


def test_matrix_is_in_defect_order_and_shows_both_counts():
    lines = report.matrix_table(MATRIX).splitlines()
    assert lines[2] == r"| D01 | First \| one. | site | VS | 1 | 1 | EC020 | - |"
    assert lines[3] == "| D02 | Second. | programming | AE | 2 | 3 strict, 2 inclusive | CORE-1 (derived) | RL003 |"


def test_surprises_include_a_strict_only_difference():
    table = report.surprises_table(MATRIX)
    assert "D02" in table and "D01" not in table


def test_defects_in_no_listing_are_only_those_marked_none():
    unseen = MATRIX[1] | {"DEFECT_ID": "D03", "DESCRIPTION": "Third.", "LAYER": "3", "LAYER_STRICT": "3", "IN_LISTING": "none"}
    assert report.not_in_any_listing_table([*MATRIX, unseen]).splitlines()[2:] == ["| D03 | Third. | VS | 3 |"]
    assert report.not_in_any_listing_table(MATRIX) == "None.\n"


def test_false_positives_are_counted_by_rule():
    wrong = [{"SOURCE": "CORE", "RULE_ID": "R1", "TEXT": "t", "SUBJECT_HAS_DEFECT": flag} for flag in ("yes", "no", "no")]
    assert report.false_positive_table(wrong).splitlines()[2:] == ["| CORE | R1 | t | 3 | 1 |"]
    assert report.false_positive_table([]) == "None.\n"


def test_every_sweep_count_shows_the_seeds_where_the_defect_was_injected():
    lines = report.robustness_table(SWEEP, MATRIX).splitlines()
    assert lines[2] == r"| D01 | First \| one. | 3 of 3 seeds | 1 | 1 | 2 of 3 | 0 of 3 | 0 of 3 | 1 of 3 | 1 of 3 |"
    assert lines[3] == "| D02 | Second. | 2 of 3 seeds | 2 | 3 strict, 2 inclusive | 0 of 2 | 1 of 2 | 2 of 2 | 1 of 2 | 0 of 2 |"


def test_not_injected_and_seed_tables():
    assert report.not_injected_table(SWEEP).splitlines()[2:] == ["| D02 | no subject | 1 of 3 seeds | 2 |"]
    wrong = [{"SEED": "3", "SOURCE": "CORE", "RULE_ID": "R1"}] * 2
    assert report.seed_table(SWEEP, wrong).splitlines()[2:] == [
        "| 1 | 2 of 2 | 1 of 2 | 0 of 2 | 1 of 2 | 0 | 0 |", "| 2 | 1 of 2 | 1 of 1 | 0 of 1 | 0 of 1 | 0 | 0 |",
        "| 3 | 2 of 2 | 0 of 2 | 1 of 2 | 1 of 2 | 2 | 2 |"]


@pytest.mark.parametrize("name", report.PAGES)
def test_committed_pages_match_the_committed_results(name):
    make_blocks, pages = report.PAGES[name]
    if name == "robustness" and not (ROOT / pages[0]).exists():
        pytest.skip("the seed sweep has no page yet")
    blocks = make_blocks(ROOT / "output" / "results")
    for page in pages:
        text = (ROOT / page).read_text(encoding="utf-8")
        assert report.fill(text, blocks) == text, f"{page} is out of date"


def test_committed_results_hold_no_local_path():
    for path in (ROOT / "output" / "results").iterdir():
        assert not re.search(r"/home|/mnt/|/Users/|/tmp/|[A-Za-z]:\\", path.read_text(encoding="utf-8")), path.name
