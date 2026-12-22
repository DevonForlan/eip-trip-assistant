import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import calendar_trips as ct  # noqa: E402

CUSTOMERS = [
    {"name": "Alpha", "keywords": ["Alpha"], "location": "Alpha HQ", "reason": "R-A"},
    {"name": "Alpha Bank", "keywords": ["Alpha Bank"], "location": "AB site", "reason": "R-AB"},
    {"name": "Beta", "keywords": ["Beta", "BTA"], "location": "Beta HQ", "reason": "R-B"},
]

ICS = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:1
DTSTART;VALUE=DATE:20261201
DTEND;VALUE=DATE:20261203
SUMMARY:Alpha onsite
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART:20261207T010000Z
DTEND:20261207T100000Z
SUMMARY:BTA meeting
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART;VALUE=DATE:20261205
DTEND;VALUE=DATE:20261207
SUMMARY:Alpha weekend work
END:VEVENT
BEGIN:VEVENT
UID:4
DTSTART;VALUE=DATE:20261208
DTEND;VALUE=DATE:20261209
SUMMARY:Beta cancelled
STATUS:CANCELLED
END:VEVENT
BEGIN:VEVENT
UID:5
DTSTART;VALUE=DATE:20261209
DTEND;VALUE=DATE:20261210
SUMMARY:Dentist
END:VEVENT
BEGIN:VEVENT
UID:6
DTSTART;VALUE=DATE:20261210
DTEND;VALUE=DATE:20261211
RRULE:FREQ=WEEKLY
SUMMARY:Beta weekly sync
END:VEVENT
END:VCALENDAR
"""


def test_longest_keyword_wins():
    assert ct.match_customer("Alpha Bank visit", CUSTOMERS)["name"] == "Alpha Bank"
    assert ct.match_customer("Alpha visit", CUSTOMERS)["name"] == "Alpha"
    assert ct.match_customer("lunch", CUSTOMERS) is None


def test_trip_days_from_ics():
    days, skipped = ct.trip_days(ICS, CUSTOMERS, date(2026, 12, 1), date(2026, 12, 31))
    got = {d: c["name"] for d, c in days}
    assert got[date(2026, 12, 1)] == "Alpha" and got[date(2026, 12, 2)] == "Alpha"
    assert date(2026, 12, 3) not in got                      # all-day end is exclusive
    assert date(2026, 12, 5) not in got and date(2026, 12, 6) not in got   # weekend
    assert got[date(2026, 12, 7)] == "Beta"
    assert date(2026, 12, 8) not in got                      # cancelled
    assert date(2026, 12, 9) not in got                      # no customer keyword
    assert skipped == ["Beta weekly sync"]                   # recurring is reported, not guessed


def test_window_is_respected():
    days, _ = ct.trip_days(ICS, CUSTOMERS, date(2026, 12, 2), date(2026, 12, 2))
    assert [d for d, _ in days] == [date(2026, 12, 2)]


def test_without_url_falls_back_to_browser_export(monkeypatch):
    monkeypatch.delenv("GCAL_ICAL_URL", raising=False)
    monkeypatch.setattr(ct, "fetch_ics_via_browser", lambda: "BEGIN:VCALENDAR\nEND:VCALENDAR")
    assert "BEGIN:VCALENDAR" in ct.fetch_ics()


def test_expired_login_is_a_clear_error(monkeypatch):
    def boom():
        raise ct.CalendarError("Google login expired - run scripts/gcal_login.py to sign in again.")
    monkeypatch.delenv("GCAL_ICAL_URL", raising=False)
    monkeypatch.setattr(ct, "fetch_ics_via_browser", boom)
    with pytest.raises(ct.CalendarError, match="login expired"):
        ct.fetch_ics()


def test_example_config_is_valid():
    cfg = ct.load_customers(Path(__file__).resolve().parent.parent / "config" / "trip_customers.example.json")
    assert cfg[0]["keywords"]
