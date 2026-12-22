"""Open the leave form (ESSF07) in the logged-in Edge and describe every
field. READ-ONLY: it never clicks, types into, or submits anything.

Per control it records id, the label text of its table row, element type,
readonly/disabled, whether it has a value (never the value itself - it can
be personal data), whether a picker button (_btn) sits next to it, and for
<select> the option texts (reference data).

Output: printed, plus logs/leave_form_fields.json (logs/ is gitignored).

Usage:  python scripts/inspect_leave_form.py
Note:   restarts the dedicated debug Edge (fresh_session), like the flows do.
"""
import json
import sys
import time
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from main import *  # noqa: F401,F403,E402 - UTF-8 stdio, .env
from playwright.sync_api import sync_playwright  # noqa: E402

import browser  # noqa: E402
import eip_client  # noqa: E402
from punch_form import _frame_matching  # noqa: E402
from session import SessionState, wait_until_authenticated  # noqa: E402

FORM_FRAGMENT = "/ESSF07/ESSF07.aspx"
OPEN_TAB_JS = """() => { location.href = "javascript:createTab("
    + "'../../../EPI/EPIE001/EPIE001.aspx?FormID=ESSF07','ESSF07','請假申請(ESSF07)','108')"; }"""

DUMP_JS = """() => {
  const out = [];
  const clean = s => (s || '').replace(/\\s+/g, ' ').trim();
  for (const el of document.querySelectorAll('input, select, textarea, button')) {
    const id = el.id || el.name || '';
    if (!id || id.startsWith('__') || el.type === 'hidden') continue;
    const row = el.closest('tr');
    const cell = el.closest('td');
    let label = '';
    for (let c = cell && cell.previousElementSibling; c; c = c.previousElementSibling) {
      const t = clean(c.innerText); if (t) { label = t; break; }
    }
    if (!label && row) label = clean(row.innerText).slice(0, 60);
    const r = el.getBoundingClientRect();
    out.push({
      id, tag: el.tagName.toLowerCase(), type: el.type || '', label: label.slice(0, 40),
      readonly: !!el.readOnly, disabled: !!el.disabled,
      visible: r.width > 0 && r.height > 0,
      hasValue: el.tagName === 'SELECT' ? el.selectedIndex > 0 : !!el.value,
      maxlength: el.maxLength > 0 ? el.maxLength : null,
      options: el.tagName === 'SELECT' ? Array.from(el.options).map(o => clean(o.text)) : null,
      onclick: (el.getAttribute('onclick') || '').slice(0, 80),
      onblur: (el.getAttribute('onblur') || '').slice(0, 80),
    });
  }
  return out;
}"""


def main():
    with sync_playwright() as pw:
        br, context = browser.attach_context(pw, fresh_session=True)
        page = eip_client.open_homepage(context)
        if wait_until_authenticated(page, timeout_ms=60000) != SessionState.AUTHENTICATED:
            print("[error] not authenticated; stopped.")
            return
        from eip_client import find_tree_frame, wait_for_platform_frame
        if wait_for_platform_frame(page) is None:
            print("[error] platform frame never appeared.")
            return
        frame = None
        for _ in range(3):
            if _frame_matching(page, FORM_FRAGMENT) is None:
                find_tree_frame(page).evaluate(OPEN_TAB_JS)
            for _ in range(25):
                time.sleep(1)
                frame = _frame_matching(page, FORM_FRAGMENT)
                if frame is not None:
                    try:
                        if frame.evaluate("() => document.readyState == 'complete' "
                                          "&& document.querySelectorAll('input').length > 10"):
                            break
                    except Exception:  # noqa: BLE001 - mid-navigation
                        pass
                    frame = None
            if frame is not None:
                break
        if frame is None:
            print("[error] ESSF07 never loaded. Nothing was touched.")
            return
        time.sleep(2)
        fields = frame.evaluate(DUMP_JS)
        (ROOT / "logs").mkdir(exist_ok=True)
        (ROOT / "logs" / "leave_form_fields.json").write_text(
            json.dumps(fields, ensure_ascii=False, indent=1), encoding="utf-8")
        for f in fields:
            flags = "".join(x for x, on in (("R", f["readonly"]), ("D", f["disabled"]),
                                            ("H", not f["visible"]), ("v", f["hasValue"])) if on)
            extra = f" opts={f['options'][:12]}" if f["options"] else ""
            print(f"{f['id']:<24}{f['type'] or f['tag']:<9}{flags:<5}{f['label']}{extra}")


if __name__ == "__main__":
    main()
