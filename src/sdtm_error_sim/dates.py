"""Date rules shared by every phase: raw date format, age at a date and study day.

Raw dates are DD-MMM-YYYY. A partial date is UN-MMM-YYYY (day unknown) or UN-UNK-YYYY (day and month unknown).
"""

import re
from datetime import date, timedelta
from typing import NamedTuple

MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")

_RAW_DATE = re.compile(r"([0-9]{2}|UN)-([A-Z]{3})-([0-9]{4})")


class RawDate(NamedTuple):
    """A date as the site entered it; month and day are None when unknown."""

    year: int
    month: int | None
    day: int | None

    @property
    def is_complete(self) -> bool:
        return self.day is not None

    def to_date(self) -> date:
        if self.month is None or self.day is None:
            raise ValueError(f"partial date has no calendar day: {self}")
        return date(self.year, self.month, self.day)


def format_raw(d: date) -> str:
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year:04d}"


def format_partial(year: int, month: int | None = None) -> str:
    return f"UN-{'UNK' if month is None else MONTHS[month - 1]}-{year:04d}"


def parse_raw(text: str) -> RawDate:
    """Parse a raw date; raise ValueError if it is not a real date in one of the raw formats."""
    match = _RAW_DATE.fullmatch(text)
    if match is None:
        raise ValueError(f"not a raw date: {text!r}")
    day_text, month_text, year_text = match.groups()
    year = int(year_text)
    if day_text == "UN" and month_text == "UNK":
        return RawDate(year, None, None)
    if month_text not in MONTHS:
        raise ValueError(f"unknown month in raw date: {text!r}")
    month = MONTHS.index(month_text) + 1
    if day_text == "UN":
        return RawDate(year, month, None)
    date(year, month, int(day_text))  # raises ValueError when the day does not exist
    return RawDate(year, month, int(day_text))


def age_at(birth: date, ref: date) -> int:
    """Completed years at ref. A 29-FEB birthday is reached on 01-MAR in non-leap years."""
    if ref < birth:
        raise ValueError("reference date is before birth")
    return ref.year - birth.year - ((ref.month, ref.day) < (birth.month, birth.day))


def years_before(ref: date, years: int) -> date:
    """The same calendar day some years earlier: the latest birth date of a person of that age at ref."""
    try:
        return ref.replace(year=ref.year - years)
    except ValueError:  # 29-FEB does not exist in that year
        return date(ref.year - years, 2, 28)


def month_before(d: date) -> date:
    """The same day one calendar month earlier, clamped to the last day of that month."""
    last_of_previous = d.replace(day=1) - timedelta(days=1)
    return last_of_previous.replace(day=min(d.day, last_of_previous.day))


def study_day(d: date, day1: date) -> int:
    """Study day of d. Day 1 is day1 and the day before is Day -1; there is no Day 0."""
    days = (d - day1).days
    return days + 1 if days >= 0 else days


def date_for_study_day(day1: date, n: int) -> date:
    if n == 0:
        raise ValueError("there is no Day 0")
    return day1 + timedelta(days=n - 1 if n > 0 else n)


def day1_for_study_day(d: date, n: int) -> date:
    """The Day 1 for which d is study day n."""
    if n == 0:
        raise ValueError("there is no Day 0")
    return d - timedelta(days=n - 1 if n > 0 else n)
