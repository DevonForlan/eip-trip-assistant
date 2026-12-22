# Migration recovery record (2026-12-22)

The project folder moved under a synced OneDrive path. This records what was
found, what was changed, and what remains. No secrets, cookies or employee
data are recorded here.

## State before recovery

- Git: branch `main`, HEAD `56ac838`, remote `origin` = the existing GitHub
  repository (unchanged). No modified tracked files.
- Untracked real work: `src/punch_form.py`, `src/punch_main.py`,
  `tests/test_punch_form.py` (the missed-punch feature, 2026-10-27).
- ~209 OneDrive sync-conflict copies named `* - 複製*`.
- No Python packages installed for the current interpreter (3.13).

## Key finding: the newer code was in the conflict copies

For six files the `- 複製` copy was **newer and a strict superset** of the
original (2026-10-27 vs 2026-08/09): `src/browser.py`, `src/duplicate_check.py`,
`src/main.py`, `tests/test_browser.py`, `tests/test_duplicate_check.py`,
`README.md`. `punch_main.py` depends on them (`confirm_on_server`,
`punch_row_pattern`, `find_rows_via_http`, `attach_context(fresh_session=)`),
so the punch flow could not even import before this fix.

They were adopted after the diffs were read. The replaced originals are in
`.migration-backup-2026-12/` (gitignored, local only). All other `- 複製`
files were byte-identical to their originals and were left in place
(not deleted), only ignored by Git and pytest.

Behavioural change that came with the newer code, worth knowing: since the
2026-10 host move each user has **one** EIP session. The duplicate check now
runs over HTTP *before* the browser logs in, and the browser is restarted
fresh afterwards; an UNKNOWN send result is settled by asking the server,
never by resending.

## Changes made

| Change | File |
|---|---|
| Adopt newer versions (above) | 6 files |
| pytest ignores `*複製*`; collects `tests/` only | `pytest.ini` |
| Git ignores conflict copies, backup dir, live-form screenshots | `.gitignore` |
| `main(trip=None)` / `main(req=None)`: accept a prefilled request (behaviour otherwise unchanged) | `src/main.py`, `src/punch_main.py` |
| Natural-language classifier + parser (pure functions) | `src/intent_parser.py` |
| Single entry point, `--dry-run` | `src/assistant.py` |
| Read-only leave-form discovery (not yet run) | `scripts/discover_leave_form.py` |

Hard-coded old paths: none found in code, config, tests or docs. Paths are
derived from `Path(__file__)`; the Edge profile location is computed outside
the synced folder (`src/config.py`). No scheduled tasks, VS Code tasks, git
hooks or PowerShell launchers exist in the repository.

## Risk to handle by hand

`.poc-persistent-edge-profile/` (an old POC browser profile with cookies and
saved-login databases) sits inside the OneDrive-synced folder. It is
gitignored, but OneDrive is syncing it. Consider deleting it
(`scripts/poc_persistent_edge.py` is its only user).

## Test report (no EIP data touched)

| Check | Result |
|---|---|
| Unit tests | 154 passed (144 existing + 10 new parser tests) |
| Imports of all flows | OK |
| Parser on the three sentences in the brief (`--dry-run`) | routes correctly |
| Live HTTP session (GET only): login, CollectData, ESSF21 form (144,496 bytes, all markers), drafts folder | **OK** on 2026-12-22 against the host named in the local `.env`. No VPN needed on the company network. The old host name no longer resolves, so a stale `EIP_URL` is the first thing to check if this ever fails |
| Leave form discovery (GET only) | FormID `ESSF07` and control ids found - `docs/leave-form-status.md` |

## Feature status

| Feature | Code | Verified how |
|---|---|---|
| Trip (ESSF21) browser flow | complete | live submissions 2026-08 to 2026-10 (see logs/commit history); not re-run after the move |
| Trip: pure-HTTP read of the form | complete, read-only | live 2026-08; not re-run after the move |
| Trip: pure-HTTP *send* | payload builder only (`http_trip_form.py`) | **never sent** - not a finished feature; the browser flow is the sender |
| Missed punch (ESSF03) | complete (browser) | field ids verified on the live form 2026-10; unit-tested; **end-to-end send not re-run** |
| Leave | **not implemented**; ESSF07 fields verified read-only | hours rule and required fields still to confirm - `docs/leave-form-status.md` |
| Natural-language entry | trip + punch routed; leave recognised only | unit tests + dry-run |

## Blocked / needs a human

1. VPN + 2FA (FortiClient) before any live check.
2. Confirm the ESSF07 hours rule / required fields with a leave type that has balance, then build the leave flow.
3. First live dry run of the punch flow up to - and not past - the final `y`.
