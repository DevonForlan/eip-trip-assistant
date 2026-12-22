"""Find the leave-request form's FormID and field ids. READ-ONLY (GET only).

Why this exists: the leave form (menu entry 請假申請) is the one workflow
with no verified evidence yet - no FormID, no field ids, no picker or
validation rules - and none of those may be guessed (see
docs/leave-form-status.md). Needs the corporate VPN.

What it does, in order, each step printing only names/ids, never values:
  1. HttpEipClient (read_only=True: POST/PUT/PATCH/DELETE raise) signs in
     with the current Windows identity and runs the CollectData step.
  2. GETs the sidebar page and lists every createTab('...FormID=XXX',
     '...', '<title>') entry whose title mentions leave.
  3. With --form-id XXX, GETs that form exactly as the trip form is read
     (wrapper -> inner frame URL -> form) and lists its input/select ids.

STATUS: step 2 run against the real system 2026-12-22 (the sidebar HTML-escapes
its quotes as &#39;, hence the unescape).

Usage:
    python scripts/discover_leave_form.py
    python scripts/discover_leave_form.py --form-id ESSFxx
"""
import html
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from http_eip_client import HttpEipClient, _frame_src_matching  # noqa: E402

TREE_PATH = "src/_Common/AppUtil/FrameSet/tree.aspx"
CREATE_TAB = re.compile(r"createTab\(\s*'([^']*FormID=([A-Z0-9]+))'\s*,\s*'[^']*'\s*,\s*'([^']*)'", re.I)
LEAVE_TITLE = re.compile(r"請假|假")
INPUT_ID = re.compile(r"<(input|select|textarea)\b[^>]*\bid=\"([^\"]+)\"", re.I)


def main(argv):
    form_id = argv[argv.index("--form-id") + 1] if "--form-id" in argv else None
    client = HttpEipClient().authenticate()
    client.initialize_efnet()

    if form_id is None:
        resp = client._get(urljoin(client.base_url, TREE_PATH))
        resp.encoding = "utf-8"
        entries = {(fid, title) for _, fid, title in CREATE_TAB.findall(html.unescape(resp.text))}
        hits = sorted(e for e in entries if LEAVE_TITLE.search(e[1]))
        print(f"sidebar: HTTP {resp.status_code}, {len(entries)} form entries, {len(hits)} leave-like")
        for fid, title in hits:
            print(f"  {fid}  {title}")
        if not hits:
            print("No entry found. The sidebar may be built client-side - read the FormID from "
                  "the 請假申請 menu item's createTab(...) call in the browser instead.")
        return

    wrapper = client._get(urljoin(client.base_url, f"src/EPI/EPIE001/EPIE001.aspx?FormID={form_id}"))
    wrapper.encoding = "utf-8"
    inner = _frame_src_matching(wrapper.text, wrapper.url, f"{form_id}.aspx")
    if inner is None:
        print(f"HTTP {wrapper.status_code}, {len(wrapper.content):,} bytes; no {form_id}.aspx frame found.")
        return
    page = client._get(inner, headers={"Referer": wrapper.url})
    page.encoding = "utf-8"
    ids = sorted({i for _, i in INPUT_ID.findall(page.text)} - {"__VIEWSTATE"})
    print(f"{form_id}: HTTP {page.status_code}, {len(page.content):,} bytes, {len(ids)} controls")
    for i in ids:
        print(f"  {i}")


if __name__ == "__main__":
    main(sys.argv[1:])
