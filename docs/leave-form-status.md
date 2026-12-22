# Leave request (請假申請, ESSF07) - status

**Status: `src/leave_form.py` implemented and used once live (2026-12-22, full-day
B.全薪病假: 計算 returned 8.0 h / 1 day, filed successfully). Not yet wired into
`assistant.py`; there is no interactive `leave_main.py` yet.**

Method: GET-only discovery (`scripts/discover_leave_form.py`), then the form
opened in the logged-in Edge, inspected read-only (`scripts/inspect_leave_form.py`),
plus one experiment on the unsent form (picker + 計算). No document was created.

## Verified field map

| Field | id | Notes |
|---|---|---|
| 填單人 code / name | `ESSQJ004` / `005` | read-only, filled by EIP |
| 請假人 code / name | `ESSQJ007` / `008` | defaults to the filer; picker `ESSQJ008_btn` |
| 代理人 code / name | `ESSQJ030` / `031` | picker `ESSQJ031_btn`; whether it is **required** is unconfirmed |
| 假別 code | `ESSQJ036` | **read-only, set only through the picker** `ESSQJ036_btn` (F2Single, double-click a row) |
| 假別 name | `ESSQJ020` | read-only, shown after picking |
| 開始日期 | `ESSQJ021` | `YYYY/MM/DD`, defaults to today, `chkdate` on blur |
| 開始時間 | `ESSQJ022` | `HH:MM`, defaults to 09:00 |
| 結束日期 | `ESSQJ023` | `YYYY/MM/DD`, defaults to today |
| 結束時間 | `ESSQJ024` | `HH:MM`, defaults to 18:30 |
| 時數 | `ESSQJ025` | **read-only, computed** by the 計算 button (`btnCount`) |
| 天數 | `ESSQJ035` | read-only, computed |
| 請假原因/備註 | `ESSQJ026` | textarea, editable |

Hidden/duplicate controls (`ESSQJ019`, `019_t`, `033`, `033_t`, `034`, `037`) were not
needed. Extra buttons: `btnRecord` 請假記錄, `btnDetail` 可休時數, `btnCardRecord` 刷卡記錄.

**Send button:** `MasterPage_btnCreateToolSendForm` (title 傳送) in the wrapper frame
`EPIE001.aspx?FormID=ESSF07` - the same arrangement as ESSF21 / ESSF03.
Draft save is `MasterPage_btnCreateToolSaveForm` (not to be used).

## Leave types offered by the picker (code - name), 14 + 4 + 10 = 24

408 A.特休 | R1030 B.全薪病假 | 402 C.半薪病假 | 403 D.事假 | R1010 E.婚假 |
R1013 F.八日喪假 | R1031 F.六日喪假 | R1032 F.三日喪假 | R1006 G.生理假 | R1012 H.產假 |
R1009 I.產檢假 | R1028 J.陪產(檢)假 | R1007 K.公假 | R1005 L.公傷病假 | R1008 M.家庭照顧假 |
R1018 N.榮譽假 | R1020 P.安胎假 | R1025 S.公假(教召) | R1026 T.健檢假 |
R1035 彈性調整(19.特殊申請) | R1034 彈性育嬰留停 | R1023 謀職假 | R1014 天災假 | R1033 有薪事假

Pick by the exact name, as the punch reason is picked - typing a code or name
into the read-only field cannot work.

## Experiment result (important)

On an unsent form: type 408 (A.特休), 13:30-18:30, press 計算 -> the server
answered with an alert **「請假核算量超出，故不能請假！」** and left 時數/天數 empty.
So the form validates against the leave balance (or an allowed-time rule) at
計算 time. Whether that was a zero balance or a time-window rule is **not yet known**.

## Still unknown

| Needed | Status |
|---|---|
| Hours rule (lunch deduction, minimum unit, half-day times) | not observed - 計算 refused the one case tried |
| Whether 代理人 is required; any other required fields | unconfirmed |
| Attachment requirement | unconfirmed |
| Cross-day rule | unconfirmed |
| Success signal after send (document-number format) | unconfirmed - expected like ESSF21/ESSF03 (`單據:ESSF07 ... (number)`) |
| Duplicate-row pattern in the drafts folder | unconfirmed |
| Is 補登 (late filing) this same form? | unconfirmed |

## Learned from the first real filing

- 時數/天數 for a full day 09:00-18:30 = 8.0 h / 1 day (lunch excluded).
- The balance alert seen earlier with 特休 did not occur with 全薪病假.
- Document numbers are per form type: a leave and a trip can both be `…0015`.
- Withdrawing a sent form (抽單): open `EPIE001.aspx?FormID=<id>&FormType=Sent&formStatus=Display&sheetNo=<n>`,
  click `MasterPage_btnDisplayToolWithDraw`, accept the confirm, `MasterPage_btWithDrawOK`.

## Next steps

1. Pick a leave type the user really has balance for, compute a real half-day /
   full-day case on the unsent form, and record the hours/days returned.
2. Build `src/leave_form.py` on the `src/punch_form.py` pattern: verified ids,
   picker by name, 計算 and read-back of 時數, refuse to continue if 時數 is empty
   or the balance alert appears, duplicate check, two-stage confirmation, never resend.
3. Only then wire it into `src/assistant.py`.

Until then `src/assistant.py` recognises a leave sentence and says so; it never
opens or fills a leave form.
