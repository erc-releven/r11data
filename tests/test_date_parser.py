"""Tests for parsing dates and converting them to Julian day numbers."""

import unicodedata

import pytest
from convertdate import islamic, julian
from r11data.tabular.utils.date_parser import generate_date_triples
from r11data.tabular.utils.rdf_utils import crm
from rdflib import RDFS, URIRef

NODE = URIRef("https://r11.eu/rdf/resource/timespan")


def limits(text: str) -> list[tuple[int, int, int]]:
    """The first and last day of a date, in the Julian calendar."""
    return [
        julian.from_jd(float(value))
        for _, predicate, value in generate_date_triples(NODE, text)
        if predicate != RDFS.label
    ]


@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ("J 1073, January 4", (1073, 1, 4), (1073, 1, 4)),
        ("J 1073", (1073, 1, 1), (1073, 12, 31)),
        ("J 1073 - J 1075", (1073, 1, 1), (1075, 12, 31)),
        # shorthand ranges
        ("J 1098, June 13-28", (1098, 6, 13), (1098, 6, 28)),
        ("J 1048-49", (1048, 1, 1), (1049, 12, 31)),
        ("J 1048-49 TPQ", (1048, 1, 1), (1049, 12, 31)),
        # one day, year uncertain
        ("J 1100-1102, November 1", (1100, 11, 1), (1102, 11, 1)),
        ("J 1100-02, November 1", (1100, 11, 1), (1102, 11, 1)),
        # one of two years: only the outer limits are given
        ("J 1073/1074", (1073, 1, 1), (1074, 12, 31)),
        ("J 1073/74", (1073, 1, 1), (1074, 12, 31)),
        ("A 493/494", (1044, 3, 10), (1046, 3, 9)),
        ("J 1073 or 1077, January 4", (1073, 1, 4), (1077, 1, 4)),
        ("J 1077/1073, January 4", (1073, 1, 4), (1077, 1, 4)),
        # Hijri dates
        ("H 857, Jumādā al-ʾAwwal 20", (1453, 5, 29), (1453, 5, 29)),
        ("H 466", (1073, 9, 6), (1074, 8, 26)),
        ("H 466 [TAQ]", (1073, 9, 6), (1074, 8, 26)),
        ("H 466, al-Muḥarram", (1073, 9, 6), (1073, 10, 5)),
        ("H 466, al-Muḥarram 1-10", (1073, 9, 6), (1073, 9, 15)),
        ("H 466, al-Muḥarram 1 - 466, Ṣafar 1", (1073, 9, 6), (1073, 10, 6)),
        ("H 464/466", (1071, 9, 29), (1074, 8, 26)),
        ("H 464 or 466, al-Muḥarram 1", (1071, 9, 29), (1073, 9, 6)),
        ("H 464-66, al-Muḥarram 1", (1071, 9, 29), (1073, 9, 6)),
        # each end of a range uses its own calendar
        ("H 466 - J 1075", (1073, 9, 6), (1075, 12, 31)),
        ("J 1073 - H 466", (1073, 1, 1), (1074, 8, 26)),
        # an end with its own calendar is a complete date
        ("J 1100 - J 1102, November 1", (1100, 1, 1), (1102, 11, 1)),
        # centuries are leap years in the Julian calendar
        ("J 1100, February", (1100, 2, 1), (1100, 2, 29)),
        ("J 1101, February", (1101, 2, 1), (1101, 2, 28)),
        # the Byzantine year begins on September 1
        ("AM 6562, November 30", (1053, 11, 30), (1053, 11, 30)),
        ("AM 6543, March 30", (1035, 3, 30), (1035, 3, 30)),
        ("AM 6562, August 31", (1054, 8, 31), (1054, 8, 31)),
        ("AM 6562, September 1", (1053, 9, 1), (1053, 9, 1)),
        ("AM 6562", (1053, 9, 1), (1054, 8, 31)),
        ("AM 6608, February", (1100, 2, 1), (1100, 2, 29)),
    ],
)
def test_limits(text, start, end):
    assert limits(text) == [start, end]


@pytest.mark.parametrize(
    "text",
    [
        "J 1098, June 28-13",
        "J 1098, June 13-31",
        "J 1098, June-13",
        "J 1075-1073",
        "J 1099-01",
        "J 1095-05",
        "H 466, Ṣafar 30",  # this month has 29 days
        "H 466, January 4",
        "J 1073, Rajab 4",
        "HJ 466",
        # limits alone would hide the gap between these two ranges
        "J 1073-1074/1071-1072",
    ],
)
def test_impossible_ranges_are_rejected(text):
    assert limits(text) == []


def test_qualifiers_keep_their_predicates():
    predicates = {p for _, p, _ in generate_date_triples(NODE, "AM 6543 [TAQ]")}
    assert predicates == {
        RDFS.label,
        crm.P81b_begin_of_the_end,
        crm.P82b_end_of_the_end,
    }


@pytest.mark.parametrize("month", range(1, 13))
def test_every_hijri_month_name_is_read(month):
    name = islamic.MONTHS[month - 1]
    first = julian.from_jd(islamic.to_jd(493, month, 1))
    last = julian.from_jd(islamic.to_jd(493, month, islamic.month_length(493, month)))

    for text in (name, unicodedata.normalize("NFD", name)):
        assert limits(f"H 493, {text}") == [first, last]
        assert limits(f"H 493, {text} 1") == [first, first]


def test_hijri_years_follow_on_from_each_other():
    """This includes the leap years, whose last month has an extra day."""
    for year in range(390, 550):
        _, last = limits(f"H {year}")
        first, _ = limits(f"H {year + 1}")
        assert julian.to_jd(*first) - julian.to_jd(*last) == 1
