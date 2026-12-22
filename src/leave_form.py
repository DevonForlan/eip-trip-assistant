"""Fill in and submit the EIP leave-request (ESSF07 請假申請) form.

Field ids verified on the live form (2026-12-22), see docs/leave-form-status.md:
- ESSQJ036 (code) / ESSQJ020 (name): the leave type. Read-only; set only by
  the F2 picker ESSQJ036_btn (double-click a row of #dgdSingleChoose).
- ESSQJ021 / ESSQJ022: start date / time.   ESSQJ023 / ESSQJ024: end date / time.
- ESSQJ025 (hours) / ESSQJ035 (days): read-only, computed by the 計算 button.
  The server answers a balance problem with an alert
  「請假核算量超出，故不能請假！」 and leaves them empty - that is a hard stop here.
- ESSQJ026: reason / note (textarea).

submit_form() clicks a real, irreversible Send button - only call it after
the caller has the user's explicit go-ahead (see src/leave_main.py).
"""
import re
import time
from dataclasses import dataclass

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from dialog_handler import DialogRecorder
from eip_client import find_tree_frame, wait_for_platform_frame
from network_log import NetworkRecorder
from punch_form import PICK_ROW_JS, _frame_matching
from session import SessionState, check_session
from trip_form import LOG_DIR, SEND_BUTTON_SELECTOR, SEND_CLICK_TIMEOUT_MS, SubmissionResult

FORM_FRAME_FRAGMENT = "/ESSF07/ESSF07.aspx"
WRAPPER_FRAME_FRAGMENT = "EPIE001.aspx?FormID=ESSF07"
PICKER_FRAME_FRAGMENT = "F2Single.aspx"

TYPE_CODE_ID, TYPE_NAME_ID = "ESSQJ036_txt", "ESSQJ020_txt"
TYPE_BUTTON_ID = "ESSQJ036_btn"
START_DATE_ID, START_TIME_ID = "ESSQJ021_txt", "ESSQJ022_txt"
END_DATE_ID, END_TIME_ID = "ESSQJ023_txt", "ESSQJ024_txt"
HOURS_ID, DAYS_ID = "ESSQJ025_txt", "ESSQJ035_txt"
REASON_ID = "ESSQJ026_txt"
COUNT_BUTTON_ID = "btnCount"

# Names exactly as the picker lists them (verified 2026-12-22).
LEAVE_TYPES = ("A.特休", "B.全薪病假", "C.半薪病假", "D.事假", "E.婚假", "F.八日喪假",
               "F.六日喪假", "F.三日喪假", "G.生理假", "H.產假", "I.產檢假", "J.陪產(檢)假",
               "K.公假", "L.公傷病假", "M.家庭照顧假", "N.榮譽假", "P.安胎假", "S.公假(教召)",
               "T.健檢假", "彈性調整(19.特殊申請)", "彈性育嬰留停", "謀職假", "天災假", "有薪事假")

OPEN_TAB_JS = """() => { location.href = "javascript:createTab("
    + "'../../../EPI/EPIE001/EPIE001.aspx?FormID=ESSF07','ESSF07','請假申請(ESSF07)','108')"; }"""
SUBMITTED_FRAME_URL_PATTERN = re.compile(r"SheetNo=(\d{6,})")
DATE_PATTERN = re.compile(r"^\d{4}/\d{2}/\d{2}$")
TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class LeaveValidationError(ValueError):
    pass


class LeaveCalcError(RuntimeError):
    pass


@dataclass
class LeaveRequest:
    leave_type: str
    start_date: str
    end_date: str
    start_time: str = "09:00"
    end_time: str = "18:30"
    reason: str = ""

    def validate(self) -> None:
        if self.leave_type not in LEAVE_TYPES:
            raise LeaveValidationError(f"Unknown leave type {self.leave_type!r}")
        for d in (self.start_date, self.end_date):
            if not DATE_PATTERN.match(d):
                raise LeaveValidationError(f"Date must look like 2026/12/21, got {d!r}")
        for t in (self.start_time, self.end_time):
            if not TIME_PATTERN.match(t):
                raise LeaveValidationError(f"Time must look like 09:00, got {t!r}")
        if (self.start_date, self.start_time) >= (self.end_date, self.end_time):
            raise LeaveValidationError("The leave must end after it starts.")


def expected_values(req: LeaveRequest) -> dict:
    return {TYPE_NAME_ID: req.leave_type, START_DATE_ID: req.start_date,
            START_TIME_ID: req.start_time, END_DATE_ID: req.end_date,
            END_TIME_ID: req.end_time, REASON_ID: req.reason}


def mismatches(req: LeaveRequest, actual: dict) -> dict:
    """Fields that do not read back as entered, plus the two computed values:
    empty hours/days mean the server refused the calculation."""
    bad = {k: (v, actual.get(k)) for k, v in expected_values(req).items() if actual.get(k) != v}
    if not actual.get(TYPE_CODE_ID):
        bad[TYPE_CODE_ID] = ("<leave type code>", actual.get(TYPE_CODE_ID))
    for fid in (HOURS_ID, DAYS_ID):
        try:
            ok = float(actual.get(fid) or "") > 0
        except ValueError:
            ok = False
        if not ok:
            bad[fid] = ("<computed > 0>", actual.get(fid))
    return bad


def find_form_frame(page):
    return _frame_matching(page, FORM_FRAME_FRAGMENT)


def find_wrapper_frame(page):
    return _frame_matching(page, WRAPPER_FRAME_FRAGMENT)


def _form_is_ready(frame) -> bool:
    try:
        return bool(frame.evaluate(
            f"() => !!document.getElementById('{START_DATE_ID}') && document.readyState == 'complete'"))
    except Exception:  # noqa: BLE001 - mid-navigation
        return False


def open_form(page, attempts: int = 3, wait_seconds: int = 25):
    if wait_for_platform_frame(page) is None:
        raise RuntimeError("Timed out waiting for platform.aspx - the form's tab is created there.")
    for _ in range(attempts):
        if find_form_frame(page) is None:
            tree = find_tree_frame(page)
            if tree is None:
                raise RuntimeError("Sidebar frame (tree.aspx) not found.")
            tree.evaluate(OPEN_TAB_JS)
        for _ in range(wait_seconds):
            time.sleep(1)
            frame = find_form_frame(page)
            if frame is not None and _form_is_ready(frame):
                return frame
    raise TimeoutError("The leave form never finished loading. Nothing was sent.")


def _set_value(frame, field_id: str, value: str) -> None:
    frame.evaluate(
        """([id, v]) => { const e = document.getElementById(id);
            e.focus(); e.value = v;
            e.dispatchEvent(new Event('change', {bubbles: true})); e.blur(); }""",
        [field_id, value])
    time.sleep(1.5)


def _pick_type(page, frame, name: str, seconds: int = 24) -> None:
    """Choose the leave type in the F2 picker (same two timing traps as the
    punch reason: click again every 6 s while no picker shows)."""
    time.sleep(3)
    for i in range(seconds):
        if i % 6 == 0 and _frame_matching(page, PICKER_FRAME_FRAGMENT) is None:
            frame.evaluate(
                f"() => setTimeout(() => document.getElementById('{TYPE_BUTTON_ID}').click(), 0)")
        time.sleep(1)
        picker = _frame_matching(page, PICKER_FRAME_FRAGMENT)
        if picker is None:
            continue
        try:
            if not picker.evaluate("() => !!document.getElementById('dgdSingleChoose')"):
                continue
            found = picker.evaluate(PICK_ROW_JS, name)
        except Exception:  # noqa: BLE001 - picker still loading
            continue
        if found == 0:
            # The list is paged (10 a row-page); the wanted name may be on another page.
            raise RuntimeError(f"Leave type {name!r} is not on the picker's first page. Nothing was sent.")
        if found != 1:
            raise RuntimeError(f"Leave type {name!r} matched {found} picker rows. Nothing was sent.")
        time.sleep(3)
        return
    raise TimeoutError("The leave-type picker never opened. Nothing was sent.")


def read_back(frame) -> dict:
    ids = [TYPE_CODE_ID, TYPE_NAME_ID, START_DATE_ID, START_TIME_ID, END_DATE_ID, END_TIME_ID,
           HOURS_ID, DAYS_ID, REASON_ID]
    return frame.evaluate(
        "(ids) => Object.fromEntries(ids.map(i => [i, (document.getElementById(i) || {}).value]))", ids)


def fill_form(page, frame, req: LeaveRequest) -> dict:
    """Fill the form and press 計算. Returns the read-back. Any dialog
    (e.g. the balance alert) is recorded; if there is one, or hours/days stay
    empty, LeaveCalcError is raised and nothing has been sent."""
    alerts = []

    def on_dialog(d):
        alerts.append(d.message[:150])
        d.dismiss() if d.type == "confirm" else d.accept()

    page.on("dialog", on_dialog)
    try:
        _pick_type(page, frame, req.leave_type)
        frame = find_form_frame(page) or frame
        for fid, v in ((START_DATE_ID, req.start_date), (START_TIME_ID, req.start_time),
                       (END_DATE_ID, req.end_date), (END_TIME_ID, req.end_time)):
            _set_value(frame, fid, v)
        if req.reason:
            _set_value(frame, REASON_ID, req.reason)
        frame.evaluate(f"() => setTimeout(() => document.getElementById('{COUNT_BUTTON_ID}').click(), 0)")
        for _ in range(15):
            time.sleep(1)
            actual = read_back(frame)
            if actual.get(HOURS_ID) or alerts:
                break
    finally:
        page.remove_listener("dialog", on_dialog)
    if alerts:
        raise LeaveCalcError(f"The form raised: {alerts}. Nothing was sent.")
    return read_back(frame)


def submit_form(page) -> None:
    """Clicks the real Send button - irreversible. A click that times out is
    not retried; verify_submission reads the real outcome."""
    wrapper = find_wrapper_frame(page)
    if wrapper is None:
        raise RuntimeError("Wrapper frame (EPIE001.aspx?FormID=ESSF07) not found - cannot submit.")
    dialog_recorder = DialogRecorder()
    network_recorder = NetworkRecorder("send leave")
    dialog_recorder.attach(page)
    network_recorder.attach(page)
    try:
        try:
            wrapper.click(SEND_BUTTON_SELECTOR, timeout=SEND_CLICK_TIMEOUT_MS)
        except PlaywrightTimeoutError:
            pass
        page.wait_for_timeout(1500)
    finally:
        dialog_recorder.detach()
        network_recorder.detach()
        network_recorder.save(LOG_DIR / f"submit_leave_{int(time.time())}.log")
    dialog_recorder.raise_if_unexpected()


def verify_submission(page, timeout_s: int = 30) -> tuple:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        for f in page.frames:
            match = SUBMITTED_FRAME_URL_PATTERN.search(f.url)
            if match:
                return SubmissionResult.SUCCESS, f"Document number: {match.group(1)}"
        if check_session(page) == SessionState.EXPIRED:
            return SubmissionResult.UNKNOWN, "The session ended during the send."
        time.sleep(1)
    return SubmissionResult.UNKNOWN, "Timed out without seeing a document number."
