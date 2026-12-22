"""Single entry point: describe what you need in one sentence.

Usage:
    python src/assistant.py "幫我申請 12/24 09:00～18:00 出差，地點台北，事由客戶系統維護"
    python src/assistant.py "幫我補登昨天 18:05 的下班打卡，原因是忘記打卡"
    python src/assistant.py "幫我補請 12/18 下午的特休"
    python src/assistant.py --dry-run "..."      # parse only: no EIP, no browser
    python src/assistant.py                      # asks for the sentence

What it does is deliberately small: classify the sentence, show how it was
understood, ask for anything the sentence did not say (it never guesses),
then hand the finished request to the existing, verified flow - which
still shows its own summary, checks the server for a duplicate, fills the
live form, reads the values back, and only sends after a SECOND explicit
`y`. This file adds no way to send without those confirmations.
"""
import sys

from intent_parser import (Intent, IntentError, parse_request, to_punch_request,
                           to_trip_request)

PROMPTS = {
    "date": "Date (e.g. 2026/12/24)",
    "start_time": "Start time (HH:MM)",
    "end_time": "End time (HH:MM)",
    "location": "Location",
    "reason": "Reason",
    "times": "Punch time(s), comma-separated (HH:MM)",
}

KIND_LABEL = {"trip": "出差登記 (ESSF21)", "punch": "補刷卡申請 (ESSF03)",
              "leave": "請假申請", "unknown": "unknown"}


def describe(intent: Intent) -> str:
    lines = [f"Understood as: {KIND_LABEL[intent.kind]}"]
    for k, v in intent.fields.items():
        if v not in ("", None, []):
            lines.append(f"  {k:<11}: {', '.join(v) if isinstance(v, list) else v}")
    if intent.missing:
        lines.append(f"  MISSING    : {', '.join(intent.missing)}")
    lines += [f"  note       : {n}" for n in intent.notes]
    return "\n".join(lines)


def ask_for_missing(intent: Intent) -> None:
    for key in list(intent.missing):
        value = input(f"{PROMPTS.get(key, key)}: ").strip()
        if not value:
            raise IntentError(f"{key} was not provided. Nothing was sent.")
        intent.fields[key] = ([t.strip() for t in value.split(",") if t.strip()]
                              if key == "times" else value)
        intent.missing.remove(key)


def run(argv: list) -> int:
    dry_run = "--dry-run" in argv
    text = " ".join(a for a in argv if a != "--dry-run").strip()
    if not text:
        text = input("What do you need? (one sentence): ").strip()
    intent = parse_request(text)
    print(describe(intent))

    if intent.kind == "unknown":
        return 2
    if intent.kind == "leave":
        print("\nThe leave form's FormID and fields have not been discovered yet, so "
              "nothing can be filed. See docs/leave-form-status.md.")
        return 3
    if dry_run:
        print("\n--dry-run: nothing was opened or sent.")
        return 0

    try:
        ask_for_missing(intent)
        request = to_trip_request(intent) if intent.kind == "trip" else to_punch_request(intent)
    except (IntentError, ValueError) as e:
        print(f"\n[error] {e}")
        return 1

    # Imported late: these pull in Playwright and set up UTF-8 stdio.
    if intent.kind == "trip":
        import main as trip_main
        trip_main.main(trip=request)
    else:
        import punch_main
        punch_main.main(req=request)
    return 0


if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    if sys.stdin.encoding and sys.stdin.encoding.lower() != "utf-8":
        sys.stdin.reconfigure(encoding="utf-8")
    sys.exit(run(sys.argv[1:]))
