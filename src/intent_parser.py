"""Turn one natural-language sentence into a structured request.

Pure functions, no network and no browser: the result is only ever a
*proposal* that src/assistant.py shows to the user. Nothing here submits
anything, and nothing here guesses - a value that is not in the sentence is
reported in `Intent.missing` so the caller asks for it.

Three kinds are recognised:
    trip   出差登記   (ESSF21) -> trip_form.TripRequest
    punch  補刷卡申請 (ESSF03) -> punch_form.PunchRequest
    leave  請假申請            -> recognised only; the form has not been
                                  discovered yet (see docs/leave-form-status.md)
"""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

LEAVE_WORDS = ("請假", "補請", "特休", "病假", "事假", "喪假", "婚假", "產假", "陪產", "生理假",
               "家庭照顧假", "公假", "補休", "休假")
PUNCH_WORDS = ("打卡", "刷卡", "補卡")

RELATIVE_DAYS = {"大前天": -3, "前天": -2, "昨天": -1, "昨日": -1, "今天": 0, "今日": 0,
                 "明天": 1, "明日": 1, "後天": 2}

_DATE_FULL = re.compile(r"(?<!\d)(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})(?!\d)")
_DATE_MD = re.compile(r"(?<![\d:])(\d{1,2})[/月](\d{1,2})日?(?![\d:])")
_TIME = re.compile(r"(?<!\d)([01]?\d|2[0-3])[:：]([0-5]\d)(?!\d)")
_TIME_CN = re.compile(r"(?<!\d)([01]?\d|2[0-3])點(半|([0-5]?\d)分?)?")
_RANGE_SEP = r"\s*(?:[~～〜\-–—]|到|至)\s*"


class IntentError(ValueError):
    pass


@dataclass
class Intent:
    kind: str                              # trip | punch | leave | unknown
    fields: dict = field(default_factory=dict)
    missing: list = field(default_factory=list)
    notes: list = field(default_factory=list)   # things the user should double-check
    text: str = ""


def classify(text: str) -> str:
    if "出差" in text:
        return "trip"
    if any(w in text for w in LEAVE_WORDS):
        return "leave"
    if any(w in text for w in PUNCH_WORDS):
        return "punch"
    return "unknown"


def fmt_date(d: date) -> str:
    return d.strftime("%Y/%m/%d")


def parse_date(text: str, today: Optional[date] = None) -> Optional[date]:
    """First date in `text`. A bare M/D takes the current year, unless that
    lands more than 180 days ahead - then it must mean last year (a missed
    punch or leave is always about the past)."""
    today = today or date.today()
    m = _DATE_FULL.search(text)
    if m:
        return _safe_date(int(m[1]), int(m[2]), int(m[3]))
    m = _DATE_MD.search(text)
    if m:
        d = _safe_date(today.year, int(m[1]), int(m[2]))
        if d and (d - today).days > 180:
            d = _safe_date(today.year - 1, int(m[1]), int(m[2]))
        return d
    for word, delta in sorted(RELATIVE_DAYS.items(), key=lambda kv: -len(kv[0])):
        if word in text:
            return today + timedelta(days=delta)
    return None


def _safe_date(y: int, mo: int, d: int) -> Optional[date]:
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def _hhmm(h: int, mi: int) -> str:
    return f"{h:02d}:{mi:02d}"


def find_times(text: str) -> list:
    """Every clock time in `text`, in order, as HH:MM. Handles 09:00 and
    9點 / 9點半 / 9點30分."""
    found = []
    for m in _TIME.finditer(text):
        found.append((m.start(), _hhmm(int(m[1]), int(m[2]))))
    for m in _TIME_CN.finditer(text):
        minute = 30 if m[2] == "半" else int(m[3]) if m[3] else 0
        hour = int(m[1])
        if hour < 12 and re.search(r"(下午|晚上|傍晚|晚間)\s*$", text[max(0, m.start() - 3):m.start()]):
            hour += 12
        found.append((m.start(), _hhmm(hour, minute)))
    return [t for _, t in sorted(found)]


def _after(text: str, *labels: str) -> Optional[str]:
    """Text following the first of `labels`, up to the next clause break."""
    for label in labels:
        m = re.search(label + r"\s*[:：是為]?\s*([^，,。;；\n]+)", text)
        if m and m[1].strip():
            return m[1].strip()
    return None


# --- trip ---------------------------------------------------------------

def _parse_trip(text: str, today: date) -> Intent:
    it = Intent("trip", text=text)
    d = parse_date(text, today)
    times = find_times(text)
    location = _after(text, "地點", "地址")
    reason = _after(text, "事由", "原因", "因為")
    transport = _after(text, "交通方式", "交通")
    note = _after(text, "備註")
    if d:
        it.fields["date"] = fmt_date(d)
    if len(times) >= 2:
        it.fields["start_time"], it.fields["end_time"] = times[0], times[1]
    elif len(times) == 1:
        it.fields["start_time"] = times[0]
    for key, value in (("location", location), ("reason", reason),
                       ("transport", transport or ""), ("note", note or "")):
        it.fields[key] = value
    # A multi-day trip is not what the form's single date field expresses.
    if len(_DATE_FULL.findall(text)) + len(_DATE_MD.findall(_DATE_FULL.sub(' ', text))) > 1:
        it.notes.append("Several dates found - the trip form takes ONE date; only the first is used.")
    for key in ("date", "start_time", "end_time", "location", "reason"):
        if not it.fields.get(key):
            it.missing.append(key)
    return it


def to_trip_request(intent: Intent):
    from trip_form import TripRequest
    f = intent.fields
    if intent.missing:
        raise IntentError(f"Missing: {', '.join(intent.missing)}")
    if f["start_time"] >= f["end_time"]:
        raise IntentError("Start time must be before end time.")
    return TripRequest(date=f["date"], start_time=f["start_time"], end_time=f["end_time"],
                       location=f["location"], reason=f["reason"],
                       transport=f.get("transport", ""), note=f.get("note", ""))


# --- punch --------------------------------------------------------------

def _parse_punch(text: str, today: date) -> Intent:
    it = Intent("punch", text=text)
    d = parse_date(text, today)
    times = find_times(text)
    if d:
        it.fields["date"] = fmt_date(d)
    it.fields["times"] = times
    it.fields["direction"] = ("下班" if "下班" in text else "上班" if "上班" in text else "")
    reason_text = _after(text, "原因", "因為", "因")
    reason, note = "忘記刷卡", ""
    if reason_text and "忘" not in reason_text:
        if "未發" in reason_text and "卡" in reason_text:
            reason = "未發卡片"
        else:
            reason, note = "其他", reason_text
    elif not reason_text and "忘" in text:
        reason = "忘記刷卡"
    elif not reason_text:
        it.notes.append("No reason given - defaulting to 忘記刷卡; change it if that is wrong.")
    it.fields["reason"], it.fields["note"] = reason, note
    if not d:
        it.missing.append("date")
    if not times:
        # 上班/下班 alone is NOT a time - the form has no direction field,
        # only the punch times, so one must be stated.
        it.missing.append("times")
    elif it.fields["direction"] and len(times) > 1:
        it.notes.append("Several times given with 上班/下班 - all are entered as punch times.")
    return it


def to_punch_request(intent: Intent):
    from punch_form import PunchRequest
    f = intent.fields
    if intent.missing:
        raise IntentError(f"Missing: {', '.join(intent.missing)}")
    req = PunchRequest(date=f["date"], times=list(f["times"]), reason=f["reason"], note=f["note"])
    req.validate()
    return req


# --- leave --------------------------------------------------------------

def _parse_leave(text: str, today: date) -> Intent:
    it = Intent("leave", text=text)
    d = parse_date(text, today)
    if d:
        it.fields["date"] = fmt_date(d)
    for word in LEAVE_WORDS:
        if word in text and word not in ("請假", "補請", "休假"):
            it.fields["leave_type"] = word
            break
    if re.search(r"上午|早上", text):
        it.fields["part_of_day"] = "上午"
    elif re.search(r"下午", text):
        it.fields["part_of_day"] = "下午"
    elif "全天" in text or "整天" in text:
        it.fields["part_of_day"] = "全天"
    times = find_times(text)
    if times:
        it.fields["times"] = times
    it.notes.append("Leave form not discovered yet - recognised only, cannot be filed.")
    return it


def parse_request(text: str, today: Optional[date] = None) -> Intent:
    text = text.strip()
    today = today or date.today()
    kind = classify(text)
    if kind == "trip":
        return _parse_trip(text, today)
    if kind == "punch":
        return _parse_punch(text, today)
    if kind == "leave":
        return _parse_leave(text, today)
    return Intent("unknown", text=text,
                  notes=["Could not tell whether this is a trip (出差), missed punch (補打卡) "
                         "or leave (請假) request."])
