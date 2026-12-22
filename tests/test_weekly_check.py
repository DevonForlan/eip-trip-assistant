import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import weekly_check as wc  # noqa: E402


def test_weekdays_before_skips_weekends_and_today():
    days = wc.weekdays_before(date(2026, 12, 9))          # Wed 9th
    assert [d.day for d in days] == [1, 2, 3, 4, 7, 8]


def test_complete_day_is_not_a_gap():
    assert wc.find_gaps([date(2026, 12, 4)], {"2026/12/04": ["08:41", "18:10"]}, set()) == []


def test_missing_both_missing_morning_missing_evening():
    days = [date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)]
    punches = {"2026/12/10": ["19:00"], "2026/12/11": ["08:30"]}
    gaps = wc.find_gaps(days, punches, set())
    assert gaps == [{"date": "2026/12/09", "times": ["08:30", "19:00"]},
                    {"date": "2026/12/10", "times": ["08:30"]},
                    {"date": "2026/12/11", "times": ["19:00"]}]


def test_trip_leave_or_filed_form_covers_the_day():
    assert wc.find_gaps([date(2026, 12, 1)], {}, {"2026/12/01"}) == []


def test_a_noon_only_punch_counts_as_neither_morning_nor_evening():
    gaps = wc.find_gaps([date(2026, 12, 1)], {"2026/12/01": ["12:30"]}, set())
    assert gaps[0]["times"] == ["08:30", "19:00"]


def test_exclusions_by_short_or_full_date():
    gaps = [{"date": "2026/12/25", "times": ["08:30"]}, {"date": "2026/12/28", "times": ["08:30"]}]
    assert wc.parse_exclusions("12/25", gaps, 2026) == [gaps[1]]
    assert wc.parse_exclusions("2026/12/28 12/25", gaps, 2026) == []
