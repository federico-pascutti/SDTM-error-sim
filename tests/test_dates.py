"""Tests for dates.py. Every expected value is written by hand."""

from datetime import date

import pytest

from sdtm_error_sim.dates import (
    age_at,
    date_for_study_day,
    day1_for_study_day,
    format_partial,
    format_raw,
    month_before,
    parse_raw,
    study_day,
    years_before,
)

DAY1 = date(2025, 3, 10)

STUDY_DAYS = [
    (date(2025, 3, 10), 1),
    (date(2025, 3, 11), 2),
    (date(2025, 3, 9), -1),
    (date(2025, 3, 3), -7),
    (date(2025, 3, 1), -9),
    (date(2025, 3, 24), 15),
    (date(2025, 4, 7), 29),
]


@pytest.mark.parametrize("d, day", STUDY_DAYS)
def test_study_day_and_inverses(d, day):
    assert study_day(d, DAY1) == day
    assert date_for_study_day(DAY1, day) == d
    assert day1_for_study_day(d, day) == DAY1


def test_there_is_no_day_0():
    with pytest.raises(ValueError):
        date_for_study_day(DAY1, 0)
    with pytest.raises(ValueError):
        day1_for_study_day(DAY1, 0)


@pytest.mark.parametrize(
    "birth, ref, age",
    [
        (date(1990, 5, 20), date(2025, 5, 19), 34),
        (date(1990, 5, 20), date(2025, 5, 20), 35),
        (date(1990, 5, 20), date(2025, 5, 21), 35),
        (date(2000, 2, 29), date(2025, 2, 28), 24),
        (date(2000, 2, 29), date(2025, 3, 1), 25),
        (date(2000, 2, 29), date(2024, 2, 28), 23),
        (date(2000, 2, 29), date(2024, 2, 29), 24),
        (date(2025, 3, 1), date(2025, 3, 1), 0),
    ],
)
def test_age(birth, ref, age):
    assert age_at(birth, ref) == age


def test_age_before_birth_is_rejected():
    with pytest.raises(ValueError):
        age_at(date(2025, 3, 2), date(2025, 3, 1))


@pytest.mark.parametrize(
    "ref, years, expected",
    [
        (date(2025, 3, 1), 18, date(2007, 3, 1)),
        (date(2024, 2, 29), 20, date(2004, 2, 29)),
        (date(2024, 2, 29), 21, date(2003, 2, 28)),
    ],
)
def test_years_before(ref, years, expected):
    assert years_before(ref, years) == expected


@pytest.mark.parametrize(
    "text, d",
    [
        ("05-MAR-2025", date(2025, 3, 5)),
        ("31-DEC-2025", date(2025, 12, 31)),
        ("01-JAN-1960", date(1960, 1, 1)),
        ("29-FEB-2024", date(2024, 2, 29)),
    ],
)
def test_complete_dates(text, d):
    assert format_raw(d) == text
    assert parse_raw(text).is_complete
    assert parse_raw(text).to_date() == d


def test_every_month_abbreviation():
    expected = [
        "01-JAN-2025", "01-FEB-2025", "01-MAR-2025", "01-APR-2025", "01-MAY-2025", "01-JUN-2025",
        "01-JUL-2025", "01-AUG-2025", "01-SEP-2025", "01-OCT-2025", "01-NOV-2025", "01-DEC-2025",
    ]
    assert [format_raw(date(2025, month, 1)) for month in range(1, 13)] == expected


def test_partial_dates():
    assert format_partial(2025, 10) == "UN-OCT-2025"
    assert format_partial(2025) == "UN-UNK-2025"
    assert parse_raw("UN-OCT-2025") == (2025, 10, None)
    assert parse_raw("UN-UNK-2025") == (2025, None, None)
    assert not parse_raw("UN-OCT-2025").is_complete
    with pytest.raises(ValueError):
        parse_raw("UN-OCT-2025").to_date()


@pytest.mark.parametrize(
    "text",
    [
        "", "31-FEB-2025", "29-FEB-2025", "00-MAR-2025", "05-mar-2025", "5-MAR-2025", "05-ENE-2025",
        "05-UNK-2025", "2025-03-05", "05-MAR-25", "05-MAR-2025 ", "05-MAR-2025\n",
    ],
)
def test_invalid_dates_are_rejected(text):
    with pytest.raises(ValueError):
        parse_raw(text)


@pytest.mark.parametrize(
    "day, expected",
    [
        (date(2025, 3, 31), date(2025, 2, 28)),
        (date(2024, 3, 31), date(2024, 2, 29)),
        (date(2025, 10, 31), date(2025, 9, 30)),
        (date(2025, 9, 15), date(2025, 8, 15)),
        (date(2025, 1, 31), date(2024, 12, 31)),
    ],
)
def test_month_before_is_clamped_to_the_last_day(day, expected):
    assert month_before(day) == expected
