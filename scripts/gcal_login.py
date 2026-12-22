"""Open the dedicated Edge profile so you can sign in to Google Calendar once.

The profile lives in %LOCALAPPDATA%\eip-gcal-profile (outside OneDrive, never
committed). The weekly check reuses that login to export your own calendar.
Run this again only if the weekly check says the Google login expired.
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import calendar_trips as ct

subprocess.Popen([ct._edge_path(), f"--user-data-dir={ct.GCAL_PROFILE}", "--no-first-run",
                  "https://calendar.google.com/calendar/u/0/r"])
print("Sign in to Google in the Edge window, then simply close it.")
