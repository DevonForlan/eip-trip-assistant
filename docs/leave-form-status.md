# Leave request (請假申請) - status

**Status: form discovered (read-only, 2026-12-22); filing flow NOT implemented.**

## Verified on the live system (GET only, no values read or sent)

- The sidebar menu entry is `請假申請(ESSF07)` -> **FormID `ESSF07`**
  (`EPIE001.aspx?FormID=ESSF07`, inner form `ESSF07.aspx`). Related, read-only
  views: `請假資料(ESSQ08)`, `每日請假出差`. Other HR forms in the same menu:
  ESSF03 補刷卡, ESSF04 加班申請, ESSF21 出差登記.
- The form is reachable over pure HTTP with the same recipe as ESSF21.
- Controls are `ESSQJ001_txt` ... `ESSQJ037_txt`, plus `ESSQJ019_t_txt` and
  `ESSQJ033_t_txt` (a `_t_` companion suggests a coded picker, like the punch
  reason - to be confirmed). Save-type buttons: `BtnSave`, `BtnSave2`,
  `BtnTempSave`, `BtnPreRecord`.
- Labels seen next to controls (positional guess, **confirm in the browser**):
  `ESSQJ019` 假別, `ESSQJ025` 時數, `ESSQJ035` 天數, `ESSQJ026` 請假原因/備註
  (textarea), `ESSQJ030` 代理人ID, `ESSQJ007` 請假人ID, `ESSQJ027..029` 直接主管.

## Still unknown (must be confirmed, not assumed)

| Needed | Status |
|---|---|
| Which ids are start/end date and start/end time (likely ESSQJ020-024) | unlabeled in the HTML |
| Leave type: free text or coded F2 picker, and the list of types | unknown |
| Whether hours/days are typed or computed by the form | unknown |
| Minimum unit, cross-day rule, hours validation, attachment requirement | unknown |
| Is a late filing (補登) this same form? | unknown |
| The real Send button id and the document-number success signal | unknown |
| Duplicate-row pattern in the drafts folder | unknown |

## Next steps

1. Open ESSF07 in the logged-in browser **without sending** and record, for
   each field: id, label, editable or computed, picker or text, and what the
   form's own validation says (same method used for ESSF03 / ESSF21).
2. Build `src/leave_form.py` on the `src/punch_form.py` pattern (verified ids,
   read-back check, duplicate-row regex, two-stage confirmation, never resend).
3. Only then wire it into `src/assistant.py`.

Until then `src/assistant.py` recognises a leave sentence and says so; it
never opens or fills a leave form.
