import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import intent_parser as ip  # noqa: E402

TODAY = date(2026, 12, 22)


def parse(text):
    return ip.parse_request(text, today=TODAY)


def test_trip_sentence_from_the_brief():
    it = parse("幫我申請 12/24 09:00～18:00 出差，地點台北，事由客戶系統維護。")
    assert it.kind == "trip" and not it.missing
    assert it.fields["date"] == "2026/12/24"
    assert (it.fields["start_time"], it.fields["end_time"]) == ("09:00", "18:00")
    assert it.fields["location"] == "台北"
    assert it.fields["reason"] == "客戶系統維護"
    req = ip.to_trip_request(it)
    assert req.transport == "" and req.date == "2026/12/24"


def test_trip_missing_pieces_are_reported_not_guessed():
    it = parse("幫我申請 12/24 出差")
    assert set(it.missing) == {"start_time", "end_time", "location", "reason"}
    with pytest.raises(ip.IntentError):
        ip.to_trip_request(it)


def test_trip_end_before_start_rejected():
    it = parse("12/24 18:00~09:00 出差，地點台北，事由維護")
    with pytest.raises(ip.IntentError):
        ip.to_trip_request(it)


def test_punch_sentence_from_the_brief():
    it = parse("幫我補登昨天 18:05 的下班打卡，原因是忘記打卡")
    assert it.kind == "punch" and not it.missing
    assert it.fields["date"] == "2026/12/21"
    assert it.fields["times"] == ["18:05"]
    req = ip.to_punch_request(it)
    assert (req.reason, req.note) == ("忘記刷卡", "")


def test_punch_direction_alone_is_not_a_time():
    it = parse("幫我補登昨天的下班打卡")
    assert it.missing == ["times"]


def test_punch_other_reason_goes_to_note():
    it = parse("補打卡 12/18 09:30 19:00，原因是颱風日居家辦公")
    assert it.fields["reason"] == "其他" and "颱風" in it.fields["note"]
    assert it.fields["times"] == ["09:30", "19:00"]


def test_chinese_clock_forms():
    assert ip.find_times("早上9點半到下午6點") == ["09:30", "18:00"]


def test_leave_is_recognised_but_flagged():
    it = parse("幫我補請 12/18 下午的特休")
    assert it.kind == "leave"
    assert it.fields["date"] == "2026/12/18"
    assert it.fields["leave_type"] == "特休" and it.fields["part_of_day"] == "下午"
    assert any("not discovered" in n for n in it.notes)


def test_unknown():
    assert parse("今天天氣如何").kind == "unknown"


def test_bare_month_day_rolls_back_a_year_when_far_ahead():
    assert ip.parse_date("補打卡 12/30", date(2026, 3, 1)) == date(2025, 12, 30)
    assert ip.parse_date("12/24", TODAY) == date(2026, 12, 24)


def test_one_full_date_is_not_reported_as_several():
    it = parse("申請 2026/12/01 09:00-18:30 出差，地點Example Corp 100 Sample Rd 4F，事由系統建置/維運")
    assert not it.notes and not it.missing
    assert it.fields["location"] == "Example Corp 100 Sample Rd 4F"
    assert it.fields["reason"] == "系統建置/維運"
    assert ip.parse_request("12/1 12/2 出差", today=TODAY).notes
