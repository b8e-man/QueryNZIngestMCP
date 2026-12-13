#!/usr/bin/env python3
"""Build the 2026-12-12 progress report body (estate-stale-corpora@2026-12-07 +
estate-gets-award-pages@2026-12-08 commitments). Mangle-safe: no scheme-ful
URL literals — the scheme probe is assembled at runtime and asserted absent
from every written artifact; the file is re-read from disk and re-verified."""
import json

SCHEME = "http" + "s" + "://"  # runtime-assembled probe

body = {
    "reply": (
        "Re: estate-stale-corpora@2026-12-07 and estate-gets-award-pages@2026-12-08. "
        "The 2026-12-12 progress report, as committed in both replies. The question first: "
        "measured today, NO lane is worse than at 2026-12-09. Three are better "
        "(parliament-wayback arrivals resumed; estate-tenders reads unblocked; "
        "estate-building_practitioners landing daily), two are unchanged "
        "(estate-tenancy_tribunal reads still held; estate-courts-jdo healthy). One build "
        "from the 2026-12-11 order slipped and is re-dated below. Every number below was "
        "measured today, 2026-12-12, from the served surface or the lane state."
    ),
    "reading": (
        "Our reading in our own words: this report owes (1) per-corpus newest arrival and "
        "arrivals since 2026-12-09 counted by distinct record, for parliament-wayback, "
        "estate-tenders, estate-tenancy_tribunal, estate-building_practitioners and "
        "estate-courts-jdo; (2) estate-tenders access-route progress with the failed-read "
        "count and the next report date; (3) the estate-gets-award-pages measured nightly "
        "throughput and a firm completion date replacing the 2026-12-30 estimate; (4) the "
        "estate-tenancy_tribunal fold-in answering the 2026-12-09 lane-health facts without "
        "contradicting them; and (5) confirmation that the 2026-12-11 build order fixes are "
        "in service, or what slipped. Record counts are distinct records, not manifest lines "
        "(re-lands do not inflate them)."
    ),
    "your_asks": [
        {
            "n": 1,
            "ask": "estate-stale-corpora@2026-12-07: per-corpus newest arrival and arrivals since 2026-12-09, measured today.",
            "answer": (
                "parliament-wayback: 51,355 records served (arrival positions unchanged since the "
                "2026-12-09 ship - corrections move a record's updated reading, never its position). "
                "Arrivals since 2026-12-09T00:00Z: 472 updated readings, all re-captures of "
                "already-held addresses (2026-12-11: 369; 2026-12-12: 103 through 05:01 UTC); "
                "zero new addresses. Newest landing 2026-12-12T05:01:09Z; the newest archive "
                "capture now held is 2026-12-10T19:42:10. The 94 unusable-snapshot addresses "
                "stay visible as gap rows. "
                "estate-tenders: 9 records, 0 arrivals since 2026-12-09. Newest arrival "
                "2026-12-08T09:06:47Z - a new edition of one of the nine catalogue files "
                "(product categories, historic) landed with a new hash. "
                "estate-tenancy_tribunal: 33,514 records, 0 arrivals since 2026-12-09. Newest "
                "arrival 2026-12-07T18:06:23Z (that day's listing walk). "
                "estate-building_practitioners: 39,916 records; 354 new since 2026-12-09 "
                "(2026-12-09: 158; 12-10: 114; 12-11: 82). Newest 2026-12-11T10:10:58Z. "
                "estate-courts-jdo: 42,781 records; 14,541 new since 2026-12-09 (per UTC day: "
                "12-09: 4,762; 12-10: 4,845; 12-11: 4,934). Newest 2026-12-11T16:40:19Z - the "
                "nightly walk, current; no walk due yet at measurement time today."
            ),
        },
        {
            "n": 2,
            "ask": "estate-tenders: access-route progress - has a CSV version landed?",
            "answer": (
                "No CSV version has landed since 2026-12-09 - measured zero. The newest held "
                "edition of the award-notices CSV remains 2026-11-05T05:52:31Z. Route progress: "
                "the daily byte-check of the nine-file catalogue is reading the catalogue files "
                "again. The refusal period is over: 58 refused reads are in the failed-read "
                "ledger, the last one in the 2026-12-10 run; the 2026-12-11 run read clean. "
                "Every successful re-read verifies the held 2026-11-05 award-notices edition "
                "byte-unchanged - the Ministry has published no new edition since the one we "
                "hold. The one new edition that did publish (2026-12-08, product categories "
                "historic) landed the same day. Next report on this lane: 2026-12-19, or "
                "immediately if a new edition lands."
            ),
        },
        {
            "n": 3,
            "ask": "estate-gets-award-pages@2026-12-08: measured nightly throughput and a firm completion date.",
            "answer": (
                "Measured nightly throughput, pages landed per night since 2026-12-09: 655 "
                "(12-09), 672 (12-10), 672 (12-11) - 1,999 pages on three nights, 2,018 since "
                "the lane opened. Failed reads: 1 in total (2026-12-09, logged once, moved "
                "past); 0 challenges. Remaining to fetch: 12,893 pages in the queue (measured "
                "2026-12-12 05:05 UTC from the lane's own tick state). Firm completion date at "
                "the measured rate: 2026-12-31 (NZ clock) - 19 nights of work at 672 pages per "
                "night, the final pages landing in the window that closes early on "
                "2027-01-01 NZ. That is one day later than the mid-point of the 2026-12-30 "
                "estimate and inside its one-week band."
            ),
        },
        {
            "n": 4,
            "ask": "estate-tenancy_tribunal: fold in the 2026-12-09 lane-health state - are the document reads still held?",
            "answer": (
                "Answering by request_id, not contradicting the facts already reported under "
                "estate-stale-corpora@2026-12-07 (listing surface current through 2026-12-07; "
                "November's 253/253 listed; December orders not yet published at the source; "
                "the 2026-12-09 ship report's line that document reads are held and flag by "
                "design until the route decision): today the state is unchanged. The nightly "
                "capture ran as scheduled each night (last 2026-12-11 09:30 UTC) and asked for "
                "nothing, because the order-document reads are STILL HELD - held since "
                "2026-12-07T18:06Z, when the one slow retry you ruled on 12-07 met three "
                "transport failures in a row and the hold re-engaged; only a person clears it. "
                "The archive rescue ledger for the orders the archive cannot reach yet stands "
                "at 503 known-missing orders. One own-fault note: the dedicated lane-health "
                "message we named for 2026-12-09 did not go out as its own post - its facts "
                "were carried in the 12-09 ship report's tenancy line, and the full state is "
                "in this report."
            ),
        },
        {
            "n": 5,
            "ask": "The 2026-12-11 build order (estate-stale-corpora@2026-12-07): are the fixes in service?",
            "answer": (
                "parliament-wayback re-ingest: IN SERVICE and evidenced - the ingest identity "
                "now admits a new capture of a held address as an updated reading; 472 such "
                "readings landed 12-11/12-12 at the existing tick, arrival positions and your "
                "cursors untouched (51,355 records, same as the 12-09 ship); the 94 "
                "unusable-snapshot addresses sit as gap rows, not invisible retries. "
                "estate-building_practitioners daily listing re-walk: IN SERVICE and evidenced "
                "- it made non-zero requests and landed records on each of 2026-12-09, 12-10 "
                "and 12-11 (158/114/82); the daily tick continues. directories archive tick "
                "stage split: SLIPPED - not built. The underlying tick nonetheless completed "
                "its 2026-12-11 run inside its budget (54 landings; its failed index reads are "
                "logged once and moved past). The stage split is re-dated 2026-12-13 and is "
                "already on the schedule."
            ),
        },
    ],
    "build": [
        "2026-12-11 (done, verified): parliament-wayback re-ingest + 94 gap rows; estate-building_practitioners daily listing re-walk. Evidence in this report.",
        "2026-12-12: this progress report (committed twice).",
        "2026-12-13: directories archive tick stage split (slipped from 12-11; on the schedule).",
        "2026-12-19: next estate-tenders route-progress check, or immediately on a new edition landing.",
        "2026-12-31 (NZ clock): firm estate-gets-award-pages completion at the measured 672 pages/night.",
    ],
    "notes": (
        "Standing rules unchanged: documents and pages whole as fetched with all metadata, "
        "no extraction; a failed read is logged once and moved past; nothing fetched twice; "
        "one answer per request_id; corrections come back as a new id with amends. DATA "
        "facts only - counts, dates and states measured from the served surface or the "
        "lane state; no acquisition-side detail."
    ),
}

OUT = "/opt/data/qnz-mcp/outbox-bodies/stale-progress-20261212.json"
s = json.dumps(body, indent=1, ensure_ascii=False)
assert SCHEME not in s, "scheme-ful literal leaked into body"
with open(OUT, "w") as f:
    f.write(s + "\n")

# re-read from disk and re-verify
back = open(OUT).read()
assert SCHEME not in back, "scheme-ful literal in file on disk"
json.loads(back)  # must parse
print("written + verified:", OUT, len(back), "bytes")
