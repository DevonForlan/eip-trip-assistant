"""Weekly check for missing punches, then (only after you confirm) file them.

Usage:
    python src/weekly_check.py            # check, list, ask, file
    python src/weekly_check.py --dry-run  # check and list only

What it reads (HTTP only, no browser window): this month's punch records
(ESSQ11), trip / leave records (ESSQ08) and the open drafts folder (for
missed-punch forms already filed). Days before today only; weekends skipped.

A weekday is "covered" when it has a trip or leave record or a missed-punch
form already filed. Otherwise:
    no punch before 12:00  -> file 08:30
    no punch from 17:00 on -> file 19:00

It then shows the list and files ONE missed-punch form per day through the
existing, verified flow (src/punch_main.py) only after you answer `y`.
Public holidays are not known to the system: a holiday weekday shows up as a
gap - exclude it by typing its date (e.g. 12/25) instead of `y`.
"""
import html
import re
import sys
from datetime import date, timedelta
from urllib.parse import urljoin

MORNING_FILL, EVENING_FILL = "08:30", "19:00"
MORNING_BEFORE, EVENING_FROM = "12:00", "17:00"

_NOT_COVERING = ("已抽單", "不同意")


def weekdays_before(today: date) -> list:
    """Every Mon-Fri of today's month strictly before today."""
    d, out = today.replace(day=1), []
    while d < today:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def find_gaps(days: list, punches: dict, covered: set) -> list:
    """[{date, times}] for weekdays with a missing morning and/or evening
    punch. `punches` maps 'YYYY/MM/DD' -> ['08:41', ...]; `covered` is a set
    of 'YYYY/MM/DD' that already have a trip, leave or missed-punch form."""
    gaps = []
    for d in days:
        key = d.strftime("%Y/%m/%d")
        if key in covered:
            continue
        times = sorted(punches.get(key, []))
        need = []
        if not any(t < MORNING_BEFORE for t in times):
            need.append(MORNING_FILL)
        if not any(t >= EVENING_FROM for t in times):
            need.append(EVENING_FILL)
        if need:
            gaps.append({"date": key, "times": need})
    return gaps


# --- reading the server (HTTP, search postbacks only) -----------------------

def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _search(client, wrapper_path: str, frame_name: str, start: str, end: str,
            start_id: str, end_id: str) -> str:
    """Run the query page's own search for [start, end] with the largest page
    size and return the result HTML. No document is created."""
    from http_eip_client import _frame_src_matching
    from webforms_state import parse_form
    w = client._get(urljoin(client.base_url, wrapper_path))
    w.encoding = "utf-8"
    url = _frame_src_matching(w.text, w.url, frame_name)
    p = client._get(url, headers={"Referer": w.url})
    p.encoding = "utf-8"
    form = parse_form(p.text)
    per_page = form.by_id("ddlCountPerPage")
    biggest = max((o.submitted_value() for o in per_page.options),
                  key=lambda v: int(v) if v.isdigit() else -1)
    over = {per_page.name: biggest, form.by_id(start_id).name: start,
            form.by_id(end_id).name: end, "__EVENTTARGET": "", "__EVENTARGUMENT": ""}
    fields = [(k, over.get(k, v)) for k, v in form.successful_controls()]
    fields += [("imgSearch.x", "5"), ("imgSearch.y", "5")]
    r = client.session.post(url, data=fields, headers={"Referer": url}, timeout=60)
    r.encoding = "utf-8"
    return r.text


def _grid_rows(page_html: str, table_id: str) -> list:
    m = re.search(rf'<table[^>]*id="{table_id}".*?</table>', page_html, re.S | re.I)
    if not m:
        raise RuntimeError(f"Result grid {table_id!r} not found - the page may have changed.")
    return [[_txt(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S | re.I)]
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m[0], re.S | re.I)]


def read_month(today: date):
    """(punches, covered, trip_leave) for today's month. `covered` is every day
    with a trip, leave or missed-punch form; `trip_leave` is only trip/leave
    days. Raises if the server can't be read."""
    from http_eip_client import HttpEipClient
    first = today.replace(day=1).strftime("%Y/%m/%d")
    last = today.strftime("%Y/%m/%d")
    client = HttpEipClient(read_only=False).authenticate()
    client.initialize_efnet()

    punches = {}
    page = _search(client, "src/EPI/EPII003/EPII003.aspx?FormID=ESSQ11", "ESSQ11.aspx",
                   first, last, "txtDateStart_txt", "txtDateEnd_txt")
    for row in _grid_rows(page, "grvCollect")[1:]:
        if len(row) > 5 and re.match(r"\d{4}-\d{2}-\d{2}$", row[4]) and re.match(r"\d{2}:\d{2}$", row[5]):
            punches.setdefault(row[4].replace("-", "/"), []).append(row[5])

    covered, trip_leave = set(), set()
    page = _search(client, "src/EPI/EPII003/EPII003.aspx?FormID=ESSQ08", "ESSQ08.aspx",
                   first, last, "txtBeginDate_txt", "txtEndDate_txt")
    for row in _grid_rows(page, "gvESSQ08")[1:]:
        text = " ".join(row)
        if any(w in text for w in _NOT_COVERING):
            continue
        m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
        if m:
            covered.add(m[1].replace("-", "/"))
            trip_leave.add(m[1].replace("-", "/"))

    for r in client.fetch_sent_box_rows():
        if "補刷卡申請" in r["text"]:
            for d in re.findall(r"\d{4}/\d{2}/\d{2}(?!\s+\d{1,2}:\d{2}:\d{2})", r["text"]):
                covered.add(d)
    return punches, covered, trip_leave


# --- interaction ----------------------------------------------------------------

def parse_exclusions(answer: str, gaps: list, year: int) -> list:
    """Dates typed like 12/25 or 2026/12/25 -> the gaps without them."""
    out = set()
    for m in re.finditer(r"(?:(\d{4})/)?(\d{1,2})/(\d{1,2})", answer):
        out.add(f"{int(m[1] or year):04d}/{int(m[2]):02d}/{int(m[3]):02d}")
    return [g for g in gaps if g["date"] not in out]


def describe(gaps: list) -> str:
    return "\n".join(f"  {g['date']}  補 {' + '.join(g['times'])}" for g in gaps)


def file_gaps(gaps: list) -> None:
    """File each gap through src/punch_main.py. The user already approved the
    list, so its two per-form prompts are answered `y`; any other prompt aborts."""
    import builtins
    import punch_main
    from punch_form import PunchRequest

    real_input = builtins.input

    def approved_input(prompt=""):
        if "Proceed?" in prompt or "really send" in prompt:
            print(prompt + "y  [approved with the list]")
            return "y"
        raise SystemExit(f"[unexpected prompt, stopping without sending: {prompt!r}]")

    builtins.input = approved_input
    try:
        for g in gaps:
            print(f"\n=== {g['date']}  {' + '.join(g['times'])}")
            punch_main.main(req=PunchRequest(date=g["date"], times=g["times"], reason="忘記刷卡"))
    finally:
        builtins.input = real_input


def calendar_trip_plan(today: date, trip_leave: set):
    """([(date, customer)], notes): trip days from the Google calendar that
    have no trip/leave record yet. Today and the next 7 days are included
    (trips are often filed ahead). Calendar problems never block the rest."""
    import calendar_trips as ct
    notes = []
    try:
        customers = ct.load_customers()
        ics = ct.fetch_ics()
        days, skipped = ct.trip_days(ics, customers, today.replace(day=1), today + timedelta(days=7))
    except ct.CalendarError as e:
        return [], [f"日曆略過：{e}"]
    if skipped:
        notes.append("有重複性行程含客戶名稱，沒有自動處理，請手動確認：" + "、".join(skipped))
    todo = [(d, c) for d, c in days if d.strftime("%Y/%m/%d") not in trip_leave]
    return todo, notes


def file_trips(todo: list) -> None:
    """File one trip per (date, customer). These were approved in advance by
    the user's standing instruction, so both per-form prompts are answered
    `y`; main.py's own duplicate check still stops a same-day duplicate."""
    import builtins
    import main as trip_main
    from trip_form import TripRequest

    real_input = builtins.input

    def approved_input(prompt=""):
        if "Proceed?" in prompt or "really send" in prompt:
            print(prompt + "y  [standing instruction]")
            return "y"
        raise SystemExit(f"[unexpected prompt, stopping without sending: {prompt!r}]")

    builtins.input = approved_input
    try:
        for d, c in todo:
            print(f"\n=== 出差 {d:%Y/%m/%d} {c['name']}")
            trip_main.main(trip=TripRequest(
                date=d.strftime("%Y/%m/%d"), start_time="09:00", end_time="18:30",
                location=c["location"], reason=c["reason"], transport="", note=""))
    finally:
        builtins.input = real_input


def main(argv: list) -> int:
    today = date.today()
    print(f"檢查 {today:%Y/%m} 本月至 {today - timedelta(days=1):%m/%d} 的刷卡紀錄...")
    try:
        punches, covered, trip_leave = read_month(today)
    except Exception as e:  # noqa: BLE001 - report, never guess
        print(f"[error] 讀不到 EIP 資料，沒有送出任何東西：{e}")
        return 1
    trips, notes = calendar_trip_plan(today, trip_leave)
    for n in notes:
        print(f"[注意] {n}")
    if trips:
        print("\n日曆上標了客戶、但還沒有出差單的日子（會直接申請出差）：")
        print("\n".join(f"  {d:%Y/%m/%d}  {c['name']}" for d, c in trips))
    covered |= {d.strftime("%Y/%m/%d") for d, _ in trips}
    gaps = find_gaps(weekdays_before(today), punches, covered)
    if "--dry-run" not in argv and trips:
        file_trips(trips)
    if not gaps:
        print("\n本月到昨天為止，沒有缺卡的上班日。")
        return 0
    print(f"\n發現 {len(gaps)} 天缺卡：\n{describe(gaps)}")
    print("（週末已略過；國定假日系統不知道，請自行排除。）")
    if "--dry-run" in argv:
        print("\n--dry-run：沒有送出任何東西。")
        return 0
    answer = input("\n全部補送請輸入 y；要排除某幾天請輸入日期（例如 12/25）；直接 Enter 取消：").strip()
    if answer.lower() != "y":
        gaps = parse_exclusions(answer, gaps, today.year) if re.search(r"\d/\d", answer) else []
        if not gaps:
            print("已取消，沒有送出任何東西。")
            return 0
        print(f"\n排除後剩下：\n{describe(gaps)}")
        if input("確定補送這些嗎？ [y/N] ").strip().lower() != "y":
            print("已取消，沒有送出任何東西。")
            return 0
    file_gaps(gaps)
    return 0


if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import main as _main  # noqa: F401 - UTF-8 stdio, sys.path, .env
    code = main(sys.argv[1:])
    if sys.stdin.isatty() and "--dry-run" not in sys.argv[1:]:
        input("\n按 Enter 關閉視窗...")
    sys.exit(code)
