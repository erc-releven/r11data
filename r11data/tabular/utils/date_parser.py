"""Functionality for parsing and RDF-converting date entries."""

import logging
import re
from collections.abc import Iterator
from typing import Literal

import convertdate
from lodkit.types import Triple as _Triple
from pydantic import BaseModel, model_validator
from r11data.tabular.utils.rdf_utils import crm, r11spec
from r11data.utils.text import nfc
from rdflib import RDFS
from rdflib import Literal as RDFLiteral

logger = logging.getLogger(__name__)


Calendar = Literal["A", "AM", "H", "J"]
Qualifier = Literal["TAQ", "TPQ"]

MONTHS = {
    "January": 1,
    "February": 2,
    "March": 3,
    "April": 4,
    "May": 5,
    "June": 6,
    "July": 7,
    "August": 8,
    "September": 9,
    "October": 10,
    "November": 11,
    "December": 12,
}

# Hijri months are spelled as in convertdate, e.g. "Rajab" or "Rabīʿ al-ʾAwwal"
HIJRI_MONTHS = {
    nfc(name): number for number, name in enumerate(convertdate.islamic.MONTHS, start=1)
}


class DatePart(BaseModel):
    calendar: Calendar | None = None
    year: int
    month: int | None = None
    day: int | None = None
    qualifier: Qualifier | None = None


class DateRange(BaseModel):
    start: DatePart
    end: DatePart | None = None

    @model_validator(mode="after")
    def inherit_calendar(self) -> "DateRange":
        if self.end is not None and self.end.calendar is None:
            self.end.calendar = self.start.calendar
        return self


class ExpandedDateRange(BaseModel):
    start_calendar: Calendar | None = None
    end_calendar: Calendar | None = None

    start_year: int
    start_month: int
    start_day: int

    end_year: int
    end_month: int
    end_day: int

    start_qualifier: Qualifier | None = None
    end_qualifier: Qualifier | None = None


MONTH_RE = "|".join(re.escape(name) for name in (*MONTHS, *HIJRI_MONTHS))

# The end of a range starts with a number, unlike the rest of a hyphenated month name
RANGE_RE = re.compile(r"\s*-\s*(?=(?:AM|A|H|J)?\s*\d)")

DATE_RE = re.compile(
    rf"""
    ^\s*
    (?:(?P<calendar>AM|A|H|J)\s*)?
    (?P<year>\d+)
    \s*[,;:]?\s*
    (?:
        (?P<month>{MONTH_RE})
        (?:\s+(?P<day>\d{{1,2}}))?
    )?
    \s*
    (?:
        \[?(?P<qualifier>TAQ|TPQ)\]?
    )?
    \s*$
    """,
    re.VERBOSE,
)


def get_month_number(name: str, calendar: str | None) -> int:
    months = HIJRI_MONTHS if calendar == "H" else MONTHS
    if name not in months:
        raise ValueError(f"Month {name!r} doesn't belong to calendar {calendar!r}")
    return months[name]


def parse_date_part(text: str, default_calendar: str | None = None) -> DatePart:
    """Parse a single date, or one end of a range.

    The end of a range usually leaves out the calendar, e.g. "466, Ṣafar 1" in
    "H 466, al-Muḥarram 1 - 466, Ṣafar 1". The calendar of the start is then passed
    as the default, to show which calendar's months to look the name up in.
    """
    match = DATE_RE.match(text)

    if not match:
        raise ValueError(f"Invalid date part: {text!r}")

    month_name = match.group("month")
    calendar = match.group("calendar")

    return DatePart(
        calendar=calendar,
        year=int(match.group("year")),
        month=(
            get_month_number(month_name, calendar or default_calendar)
            if month_name
            else None
        ),
        day=int(match.group("day")) if match.group("day") else None,
        qualifier=match.group("qualifier"),
    )


def complete_range(
    start: DatePart, end: DatePart, end_text: str
) -> tuple[DatePart, DatePart]:
    """Fill in what a shorthand range leaves out.

    - "J 1098, June 13-28": the end is a day in the month of the start.
    - "J 1048-49": the end year takes its missing digits from the start year.
    - "J 1100-1102, November 1": the month and day apply to both years. The actual
      date is November 1 in one of these years; the range only gives its limits.
    """
    if end.calendar is not None:
        return start, end

    # taken from the text to keep leading zeros, as in "J 1100-02"
    start_year, end_year = str(start.year), re.findall(r"\d+", end_text)[0]

    if len(end_year) < len(start_year):
        if start.month is None:
            prefix = start_year[: len(start_year) - len(end_year)]
            end = end.model_copy(update={"year": int(prefix + end_year)})
        elif start.day is not None and end.month is None:
            end = end.model_copy(
                update={"year": start.year, "month": start.month, "day": end.year}
            )
        else:
            raise ValueError(f"Ambiguous end of range: {end_year!r}")

    if start.month is None and end.month is not None:
        start = start.model_copy(update={"month": end.month, "day": end.day})

    return start, end


ALTERNATIVE_YEARS_RE = re.compile(
    r"""
    ^\s*
    (?P<calendar>(?:AM|A|H|J)?)\s*
    (?P<first>\d+)
    \s*(?:/|\bor\b)\s*
    (?P<second>\d+)
    (?P<rest>[^/]*)
    $
    """,
    re.VERBOSE,
)


def parse_alternative_years(text: str) -> DateRange | None:
    """Parse a date in one of two years, e.g. "J 1073/1074" or "J 1073 or 1077, May 5".

    Only the outer limits are kept: the start of the earlier date and the end of the
    later one. That it must be one or the other is recorded in the label alone.
    """
    if not (match := ALTERNATIVE_YEARS_RE.match(text)):
        return None

    calendar, first, second, rest = match.group("calendar", "first", "second", "rest")
    if RANGE_RE.search(rest):
        return None

    second = first[: max(len(first) - len(second), 0)] + second  # "J 1073/74"
    start, end = (
        parse_date_part(f"{calendar} {year}{rest}")
        for year in sorted((first, second), key=int)
    )
    return DateRange(start=start, end=end)


def parse_date(text: str) -> DateRange:
    text = nfc(text)

    if (alternatives := parse_alternative_years(text)) is not None:
        return alternatives

    start_text, *rest = RANGE_RE.split(text, maxsplit=1)
    start = parse_date_part(start_text)

    if not rest:
        return DateRange(start=start)

    end = parse_date_part(rest[0], default_calendar=start.calendar)
    start, end = complete_range(start, end, rest[0])
    return DateRange(start=start, end=end)


def byzantine_to_julian_year(year: int, month: int) -> int:
    """Julian year of a month in a Byzantine year, which begins on September 1."""
    return year - (5509 if month >= 9 else 5508)


def lower_bound(part: DatePart) -> tuple[int, int, int]:
    first_month = 9 if part.calendar == "AM" else 1

    return (
        part.year,
        part.month or first_month,
        part.day or 1,
    )


def upper_bound(part: DatePart) -> tuple[int, int, int]:
    if part.month is None:
        match part.calendar:
            case "A":
                return part.year, 13, 5
            case "AM":
                return part.year, 8, 31
            case "H":
                last_day = convertdate.islamic.month_length(part.year, 12)
                return part.year, 12, last_day
            case "J" | None:
                return part.year, 12, 31
            case _:
                raise AssertionError("unreachable")

    if part.day is None:
        match part.calendar:
            case "A":
                if 1 <= part.month <= 12:
                    return part.year, part.month, 30
                if part.month == 13:
                    return part.year, 13, 5
                raise ValueError(f"Invalid Armenian month: {part.month}")

            case "AM":
                julian_year = byzantine_to_julian_year(part.year, part.month)
                last_day = convertdate.julian.month_length(julian_year, part.month)
                return part.year, part.month, last_day

            case "H":
                last_day = convertdate.islamic.month_length(part.year, part.month)
                return part.year, part.month, last_day

            case "J" | None:
                last_day = convertdate.julian.month_length(part.year, part.month)
                return part.year, part.month, last_day

            case _:
                raise AssertionError("unreachable")

    return part.year, part.month, part.day


def expand_date_range(date_range: DateRange) -> ExpandedDateRange:
    start_part = date_range.start
    end_part = date_range.end or date_range.start

    start_year, start_month, start_day = lower_bound(start_part)
    end_year, end_month, end_day = upper_bound(end_part)

    return ExpandedDateRange(
        start_calendar=start_part.calendar,
        end_calendar=end_part.calendar,
        start_year=start_year,
        start_month=start_month,
        start_day=start_day,
        end_year=end_year,
        end_month=end_month,
        end_day=end_day,
        start_qualifier=start_part.qualifier,
        end_qualifier=end_part.qualifier,
    )


def parse_and_expand_date(text: str) -> ExpandedDateRange:
    return expand_date_range(parse_date(text))


##################################################
#### converters


def byzantine_to_jd(year: int, month: int, day: int):
    return convertdate.julian.to_jd(
        year=byzantine_to_julian_year(year, month), month=month, day=day
    )


def hijri_to_jd(year: int, month: int, day: int):
    """Convert a date in the tabular Hijri calendar.

    Months began when the new moon was seen, so the actual day can differ slightly.
    """
    # convertdate would carry a surplus day over into the next month
    if not 1 <= day <= convertdate.islamic.month_length(year, month):
        raise ValueError(f"Month {month} of {year} AH doesn't have a day {day}")

    return convertdate.islamic.to_jd(year, month, day)


jd_converters = {
    "AM": byzantine_to_jd,
    "A": convertdate.armenian.to_jd,
    "H": hijri_to_jd,
    "J": convertdate.julianday.from_julian,
}
##################################################


def _get_start_predicate(start_qualifier):
    match start_qualifier:
        case "TAQ":
            return crm.P81b_begin_of_the_end
        case "TPQ":
            return crm.P82a_begin_of_the_begin
        case None:
            return crm.P82a_begin_of_the_begin
        case _:
            assert False, "This should never happen."


def _get_end_predicate(end_qualifier):
    match end_qualifier:
        case "TAQ":
            return crm.P82b_end_of_the_end
        case "TPQ":
            return crm.P81a_end_of_the_begin
        case None:
            return crm.P82b_end_of_the_end
        case _:
            assert False, "This should never happen."


def generate_date_triples(e52_node, date: str) -> Iterator[_Triple]:
    try:
        date_range = parse_and_expand_date(date)

        start_converter = jd_converters[date_range.start_calendar]
        end_converter = jd_converters[date_range.end_calendar]

        start_predicate = _get_start_predicate(date_range.start_qualifier)
        end_predicate = _get_end_predicate(date_range.end_qualifier)

        start_date = start_converter(
            date_range.start_year, date_range.start_month, date_range.start_day
        )
        end_date = end_converter(
            date_range.end_year, date_range.end_month, date_range.end_day
        )

        if start_date > end_date:
            raise ValueError("Range ends before it starts")

    except Exception as exc:
        logger.warning(
            "Unable to compute date for %r: %s",
            date,
            exc,
        )
        return
    else:
        yield (e52_node, RDFS.label, RDFLiteral(date))
        yield (
            e52_node,
            start_predicate,
            RDFLiteral(start_date, datatype=r11spec.JulianDay),
        )
        yield (
            e52_node,
            end_predicate,
            RDFLiteral(end_date, datatype=r11spec.JulianDay),
        )
