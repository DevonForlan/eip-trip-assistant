# Leave request (補請假 / 請假補登) - status

**Status: not implemented. Blocked on discovery; nothing here is guessed.**

## What is actually known

Only that the sidebar of the HR forms module has a menu entry labelled
`請假申請(E..` (truncated in `config/selectors.discovered.json`, the 2026-08
sidebar capture). Next to it: `出差登記(ESSF21)` and `補刷卡申請(ESSF03)`.

## What is NOT known (and must be read from the live system)

| Needed | Why it cannot be assumed |
|---|---|
| FormID | The label is truncated. The two known FormIDs (ESSF21, ESSF03) do not follow the menu order |
| Field ids (leave type, start/end date + time, hours, reason, attachment) | Trip and punch forms use opaque ids (`ESSCCDJ0xx`, `ESSBSK0xx`) |
| Whether leave type is free text or a coded F2 picker | The punch form's reason is a coded F2 picker, not free text (typed names fail validation) |
| Minimum unit, cross-day rule, hours calculation, attachment requirement | Server/tenant rules |
| Whether a "late filing" (補登) is the same form or a separate one | Unknown |

## Next steps (need the corporate VPN)

1. `python scripts/discover_leave_form.py` - read-only (GET only); lists the
   leave-like menu entries with their FormIDs. Written offline and **not yet
   run**; if the sidebar is built client-side it will say so, and the FormID
   can be read from the menu item's `createTab(...)` call in the browser.
2. `python scripts/discover_leave_form.py --form-id <ESSFxx>` - lists the
   form's control ids.
3. Build `src/leave_form.py` on the same pattern as `src/punch_form.py`
   (verified ids, read-back check, F2 picker handling, duplicate-row regex,
   two-stage confirmation) and record the evidence in `docs/`.

Until then `src/assistant.py` recognises a leave sentence and says so; it
never opens or fills a leave form.
