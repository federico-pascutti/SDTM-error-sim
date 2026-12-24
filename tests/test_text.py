"""ASCII conversion of site free text, with hand-written expected values."""

import pytest

from sdtm_error_sim import assumptions as sim
from sdtm_error_sim.text import to_ascii


@pytest.mark.parametrize("raw, expected", [
    ("náuseas", "nauseas"),
    ("losartán", "losartan"),
    ("miopía", "miopia"),
    ("hipertensión arterial", "hipertension arterial"),
    ("dermatitis atópica", "dermatitis atopica"),
    ("pingüino", "pinguino"),
    ("ñandú", "nandu"),
    ("cefalea", "cefalea"),
    ("", ""),
])
def test_to_ascii(raw, expected):
    assert to_ascii(raw) == expected


@pytest.mark.parametrize("raw", ["¿dolor?", "38 ºC", "dolor – leve"])
def test_other_non_ascii_is_an_error(raw):
    with pytest.raises(ValueError):
        to_ascii(raw)


def term_lists() -> list[str]:
    terms = [sim.SAR_TERM, sim.WITHDRAWAL_AE_TERM]
    terms += [c.term for c in sim.OTHER_CONDITIONS]
    terms += list(sim.AE_OTHER_TERM_WEIGHTS)
    for counts in sim.AE_MAIN_TERM_COUNTS.values():
        terms += list(counts)
    for meds in list(sim.CHRONIC_CM.values()) + list(sim.ACUTE_CM.values()):
        terms += [m.name for m in meds]
    terms += list(sim.CHRONIC_CM) + list(sim.ACUTE_CM)
    return terms


def test_no_enye_in_any_term_list():
    """Removing accents must not change a term's meaning: no term may contain ñ."""
    assert [t for t in term_lists() if "ñ" in t.lower()] == []


def test_every_term_converts():
    for term in term_lists():
        assert to_ascii(term).isascii()
