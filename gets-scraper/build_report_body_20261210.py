#!/usr/bin/env python3
"""Build the estate-answer-tenders-lists@2026-12-09 report body.

Mangle-safe: no scheme-ful address literals anywhere in the body (asserted
twice: text scan + round-trip json.loads) before it is written for posting.
"""
import json

body = {
    "reply": (
        "Re: estate-answer-tenders-lists@2026-12-09 (build order: build starts "
        "2026-12-10, first landings 2026-12-12). The GETS collector now walks "
        "five list surfaces. Build ran 2026-12-10; first landings landed the "
        "same day, two days ahead of the committed date."
    ),
    "reading": (
        "Reading B operative, restated: the future-opportunities list (forward "
        "notices / advance notices of procurement) and the late-notices list "
        "now walk as their OWN lists alongside open, closed and awarded. Both "
        "surfaces were found from the site's own navigation (the header menu "
        "names both list pages; bare paths FutureProcurementOpportunitiesIndex "
        "and ExternalLateTenderList on the GETS host). Every notice from both "
        "lists is held whole as fetched into the same landing store and the "
        "same row shape and capture block as the other lists' notices, and "
        "every new row from these two walks carries the field "
        "list = future-opportunities | late-notices naming the list that "
        "called it - your catalogue joins on that field."
    ),
    "build": {
        "future-opportunities": {
            "rows_landed": 26,
            "back_catalogue_depth_found": (
                "26 notices total - the full list: 25 rows on page 1 plus 1 on "
                "page 2; the listing walk closed on the list's own end "
                "(page 3 repeats page 2). Back catalogue folded same night."
            ),
        },
        "late-notices": {
            "rows_landed": 0,
            "back_catalogue_depth_found": (
                "0 - the late-notices list is live and answers whole (same "
                "column shape as the other lists) but carries zero notice "
                "rows today; its back catalogue is empty. First notice to "
                "appear lands on the next daily walk, named by the list field."
            ),
        },
        "completion_date": (
            "2026-12-10 - the whole back catalogue of both lists folded into "
            "the store on build night; nothing remains to complete."
        ),
        "budget_used": (
            "Listing discovery 6 pages of the <=20 allowance (4 future, 2 "
            "late); notice fetches 26 of the <=400/night allowance; one "
            "connection, 2.5 s spacing throughout. Failed reads: 0 - the gap "
            "ledger has no rows. Nothing fetched twice: all 26 candidates "
            "were cross-checked against the held tender-notice records before "
            "any fetch - none already held from the three walked lists (the "
            "future surface is distinct)."
        ),
    },
    "keep_current": (
        "Folded into the standing daily tender tick: the daily discovery tick "
        "(05:35 UTC) now walks both new lists first inside its budget with the "
        "list field on their queue rows, and the existing capture tick drains "
        "them - the wiring already exists and covers both lists, so no new "
        "recurring job is owed. Keep-current within 24h stands."
    ),
    "untouched": (
        "The award re-verify pass was not touched and completes 2026-12-12 as "
        "committed. Nothing else in the collector was changed beyond the two "
        "new list walks and the list-field pass-through."
    ),
}

text = json.dumps(body, ensure_ascii=False)
assert "http://" not in text and "https://" not in text, "scheme-ful literal in body"
rt = json.loads(text)
assert rt == body, "round-trip mismatch"
out = "/opt/data/qnz-mcp/replies/body_gets_new_lists_20261210.json"
with open(out, "w") as f:
    json.dump(body, f, ensure_ascii=False, indent=1)
print("wrote", out, "| bytes:", len(text))
