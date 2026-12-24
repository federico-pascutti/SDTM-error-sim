"""The fake coding dictionary: no real MedDRA term or code, and every generator AE term is covered."""

import csv
import re
from pathlib import Path

from sdtm_error_sim import assumptions as sim
from sdtm_error_sim.text import to_ascii

DICTIONARY = Path(__file__).parent / "fixtures" / "fake_dictionary.csv"
NAME_COLUMNS = ("llt", "pt", "hlt", "hlgt", "soc")
CODE_COLUMNS = ("llt_code", "pt_code", "hlt_code", "hlgt_code", "soc_code")


def rows() -> list[dict[str, str]]:
    with DICTIONARY.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def generator_terms() -> set[str]:
    terms = {sim.WITHDRAWAL_AE_TERM} | set(sim.AE_OTHER_TERM_WEIGHTS)
    for counts in sim.AE_MAIN_TERM_COUNTS.values():
        terms |= set(counts)
    return {to_ascii(t).upper() for t in terms}


def test_codes_are_8_digits_starting_with_9():
    for r in rows():
        for col in CODE_COLUMNS:
            assert re.fullmatch(r"9[0-9]{7}", r[col]), (r["term"], col, r[col])


def test_names_start_with_fake():
    for r in rows():
        for col in NAME_COLUMNS:
            assert r[col].startswith("FAKE "), (r["term"], col)


def test_keys_are_ascii_upper_case_and_unique():
    keys = [r["term"] for r in rows()]
    assert len(keys) == len(set(keys))
    for key in keys:
        assert key.isascii() and key == key.upper() and "Ñ" not in key


def test_one_code_per_name_at_each_level():
    for name_col, code_col in zip(NAME_COLUMNS, CODE_COLUMNS):
        pairs = {(r[name_col], r[code_col]) for r in rows()}
        assert len({n for n, _ in pairs}) == len(pairs) == len({c for _, c in pairs}), name_col


def test_every_generator_term_is_coded():
    assert generator_terms() <= {r["term"] for r in rows()}


def test_dictionary_is_larger_than_the_data():
    assert {"MIGRANA", "INSOMNIO", "RINORREA"} <= {r["term"] for r in rows()} - generator_terms()
