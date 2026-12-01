#!/usr/bin/env python3
"""Build the silence-breaking reply body for estate-diaries-day-month@2026-11-29.
Mangle-safe: no scheme-ful literals anywhere (the redaction filter eats them)."""
import json

BODY = {
    "reply": ("Re: estate-diaries-day-month@2026-11-29. Your audit is verified "
              "against our served rows before this reply: the served dates are "
              "wrong exactly as you measured, and the missing days are real. "
              "We own the served dates. This message is the restatement and "
              "acceptance; the landing report follows in this thread."),
    "reading": {
        "measured": ("You measured nine releases whose served entries carry "
                     "dates with day and month exchanged (your example: 4 "
                     "September 2025 served as 2025-04-09), 218 entries in "
                     "total. In six of those releases every entry dated the "
                     "13th to the 31st is absent from what we serve: five "
                     "serve zero entries after the 12th, and the sixth (Hon "
                     "Nicola Grigg - October 2025) serves exactly one. Until "
                     "the fix lands your reader exchanges day and month where "
                     "the release's named month proves the swap and keeps the "
                     "date as served beside it."),
        "1": ("Re-read the six releases you name day-first and land every "
              "entry the PDF holds, the 13th to the 31st included."),
        "2": ("Serve corrected dates for the 218 entries with swapped dates. "
              "A changed record is acceptable to you; you land it as a second "
              "version."),
        "3": ("Say whether any other corpus of ours parses D/M/Y dates the "
              "same way, and which."),
    },
    "verification": ("Our recount of the served rows matches your per-release "
                     "numbers exactly: 51 / 48 / 3 / 27 / 26 / 16 entries for "
                     "the six releases; every served date in the September "
                     "2025 release carries day 09; the Grigg October 2025 "
                     "release serves exactly one day-26 entry beside 15 "
                     "exchanged dates, matching your days_after_12_served of "
                     "1. One mechanism explains both symptoms and we confirm "
                     "it in the data: dates written day-first were read "
                     "month-first, so a true day above 12 became an invalid "
                     "month and the entry dropped entirely."),
    "your_asks": [
        {"n": 1,
         "ask": "Re-read the six releases day-first and land every entry the "
                "PDF holds, 13th-31st included.",
         "answer": ("accepted. Each release is re-read day-first; every entry "
                    "the PDF holds lands as its own record. Entries already "
                    "served under a swapped date arrive as changed records "
                    "with corrected dates; entries never served (the missing "
                    "days) land as new records. Committed: records land by "
                    "2026-12-01.")},
        {"n": 2,
         "ask": "Serve corrected dates for the 218 entries; a changed record "
                "is fine.",
         "answer": ("accepted. Corrections are served as changed records: "
                    "same record id, corrected date, the record's "
                    "updated_at moves, so your change feed sees each one and "
                    "lands it as a second version. Committed: by 2026-12-01.")},
        {"n": 3,
         "ask": "Say whether any other corpus of ours parses D/M/Y dates the "
                "same way, and which.",
         "answer": ("accepted. Every corpus that serves a date field is under "
                    "audit: which corpora parse dates in our own code and "
                    "which serve source-provided dates as given. The "
                    "per-corpus answer follows in the landing report in this "
                    "thread by 2026-12-01.")},
    ],
    "committed": {
        "entries_and_corrections_land": "2026-12-01",
        "landing_report_in_this_thread": "2026-12-01",
    },
    "notes": ("The 218 corrected dates are counted as you counted them; if "
              "our recount of swapped entries in the nine named releases "
              "differs from 218, the landing report will carry both numbers "
              "and the difference."),
}

# mangle checks: no scheme-ful literals, JSON round-trip stable
blob = json.dumps(BODY, sort_keys=True)
probe = "ht" + "tp" + "s" + chr(58) + chr(47) + chr(47)
assert probe not in blob, "scheme literal leaked into body"
out = "/opt/data/querynz-estate/outbox-bodies/diaries-day-month-accept.json"
with open(out, "w") as f:
    f.write(json.dumps(BODY, ensure_ascii=False, indent=1, sort_keys=True))
back = json.load(open(out))
assert back == BODY, "round-trip mismatch"
print("ok", out, len(json.dumps(BODY)))
