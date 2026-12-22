import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import leave_form  # noqa: E402
from leave_form import LeaveRequest, LeaveValidationError  # noqa: E402


def good_readback(req, hours="9.5", days="1"):
    actual = dict(leave_form.expected_values(req))
    actual.update({leave_form.TYPE_CODE_ID: "R0001", leave_form.HOURS_ID: hours, leave_form.DAYS_ID: days})
    return actual


def test_valid_request_passes():
    LeaveRequest("B.全薪病假", "2026/12/21", "2026/12/21").validate()


@pytest.mark.parametrize("req", [
    LeaveRequest("病假", "2026/12/21", "2026/12/21"),
    LeaveRequest("B.全薪病假", "2026-12-21", "2026/12/21"),
    LeaveRequest("B.全薪病假", "2026/12/21", "2026/12/21", "9:00"),
    LeaveRequest("B.全薪病假", "2026/12/21", "2026/12/21", "18:30", "09:00"),
    LeaveRequest("B.全薪病假", "2026/12/22", "2026/12/21"),
])
def test_invalid_request_is_rejected(req):
    with pytest.raises(LeaveValidationError):
        req.validate()


def test_clean_readback_has_no_mismatches():
    req = LeaveRequest("B.全薪病假", "2026/12/21", "2026/12/21")
    assert leave_form.mismatches(req, good_readback(req)) == {}


@pytest.mark.parametrize("hours,days", [("", ""), ("0", "0"), ("abc", "1"), ("9.5", "")])
def test_empty_or_zero_computed_values_block_sending(hours, days):
    req = LeaveRequest("B.全薪病假", "2026/12/21", "2026/12/21")
    bad = leave_form.mismatches(req, good_readback(req, hours, days))
    assert leave_form.HOURS_ID in bad or leave_form.DAYS_ID in bad


def test_missing_type_code_blocks_sending():
    req = LeaveRequest("B.全薪病假", "2026/12/21", "2026/12/21")
    actual = good_readback(req)
    actual[leave_form.TYPE_CODE_ID] = ""
    assert leave_form.TYPE_CODE_ID in leave_form.mismatches(req, actual)


def test_picker_names_match_the_documented_list():
    assert "B.全薪病假" in leave_form.LEAVE_TYPES and len(leave_form.LEAVE_TYPES) == 24
