"""Find trip days from a Google Calendar (private iCal address).

A calendar event whose title contains a customer keyword (see
config/trip_customers.json) marks a trip day at that customer. Pure parsing
plus one HTTP GET of the iCal address; the address is read from the
GCAL_ICAL_URL environment variable and is never printed or logged - it works
like a password.

Limits, deliberately visible rather than hidden:
- Recurring events (RRULE) are NOT expanded; one that matches a customer is
  reported in `skipped_recurring` so the caller can tell the user.
- Cancelled events are ignored. Weekends are skipped.
"""
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "trip_customers.json"


class CalendarError(RuntimeError):
    pass


def load_customers(path: Path = CONFIG_PATH) -> list:
    if not path.exists():
        raise CalendarError(f"{path.name} not found - copy config/trip_customers.example.json and fill it in.")
    customers = json.loads(path.read_text(encoding="utf-8"))["customers"]
    for c in customers:
        for key in ("name", "keywords", "location", "reason"):
            if not c.get(key):
                raise CalendarError(f"Customer entry {c.get('name')!r} is missing {key!r}.")
    return customers


def match_customer(summary: str, customers: list):
    """First customer with a keyword in the title, or None. Longest keyword
    wins so a specific keyword is not shadowed by a short one."""
    best = None
    for c in customers:
        for kw in c["keywords"]:
            if kw and kw in summary and (best is None or len(kw) > best[0]):
                best = (len(kw), c)
    return best[1] if best else None


def fetch_ics(url: str = None, timeout: int = 30) -> str:
    import requests
    url = url or os.environ.get("GCAL_ICAL_URL", "").strip()
    if not url:
        raise CalendarError("GCAL_ICAL_URL is not set in .env.")
    try:
        r = requests.get(url, timeout=timeout)
        r.raise_for_status()
    except Exception as e:  # noqa: BLE001 - never echo the URL (it is a secret)
        raise CalendarError(f"Could not download the calendar ({type(e).__name__}).") from None
    if "BEGIN:VCALENDAR" not in r.text:
        raise CalendarError("The address did not return an iCal calendar.")
    return r.text


def _to_date(value) -> date:
    if isinstance(value, datetime):
        return (value.astimezone() if value.tzinfo else value).date()
    return value


def trip_days(ics_text: str, customers: list, first: date, last: date) -> tuple:
    """([(date, customer)], skipped_recurring_titles) for weekdays in [first, last].
    All-day events end on the day BEFORE DTEND (iCal's end is exclusive); a
    timed event spans from its start date to its end date."""
    from icalendar import Calendar
    cal = Calendar.from_ical(ics_text)
    found, skipped = {}, []
    for ev in cal.walk("VEVENT"):
        summary = str(ev.get("SUMMARY", ""))
        customer = match_customer(summary, customers)
        if customer is None or str(ev.get("STATUS", "")).upper() == "CANCELLED":
            continue
        if ev.get("RRULE"):
            skipped.append(summary)
            continue
        start = _to_date(ev.decoded("DTSTART"))
        raw_end = ev.decoded("DTEND") if ev.get("DTEND") else None
        if raw_end is None:
            end = start
        elif isinstance(raw_end, datetime):
            end = _to_date(raw_end)
        else:
            end = raw_end - timedelta(days=1)
        d = max(start, first)
        while d <= min(end, last):
            if d.weekday() < 5:
                found.setdefault(d, customer)
            d += timedelta(days=1)
    return sorted(found.items()), skipped
