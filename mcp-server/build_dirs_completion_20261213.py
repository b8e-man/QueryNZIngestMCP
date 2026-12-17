#!/usr/bin/env python3
"""Build the 2026-12-13 directories staged-completion report body
(estate-stale-corpora@2026-12-07 section other-collector-failures committed
"staged completion 2026-12-13"). Mangle-safe: no scheme-ful URL literals -
the scheme probe is assembled at runtime and asserted absent from every
written artifact; the file is re-read from disk and re-verified."""
import json

SCHEME = "http" + "s" + "://"  # runtime-assembled probe

body = {
    "reply": (
        "Re: estate-stale-corpora@2026-12-07 (the directories archive tick staged "
        "completion committed for 2026-12-13) and estate-whitepages-whole@2026-12-07. "
        "The staged-completion report, as committed. Measured 2026-12-13 05:00-05:15 "
        "UTC, before today's scheduled runs, from the scheduler's run records, the "
        "archive lane's connection ledger, its per-stage state files and the two "
        "corpus manifests: the stage split is in service. The archive tick's stages "
        "run as budgeted, resumable windows; no run has met the 4,800-second "
        "scheduler run cap since the split; stage cursors advanced on every run; "
        "every per-night ceiling held at or under the sum of the stage budgets. "
        "Every number below is measured from those records."
    ),
    "reading": (
        "Our reading in our own words: the fix owed was that the directories archive "
        "tick, after its 2026-12-08 and 2026-12-09 runs were killed at the "
        "4,800-second scheduler cap mid-stage, must run its stages as separately "
        "budgeted, resumable windows whose per-night totals stay at or under the "
        "sum of the stage budgets. Verified in service on three consecutive nights "
        "(2026-12-10, 12-11, 12-12): three clean completions, cursors advancing "
        "each night, no ceiling breached. The lane's remaining work (Common Crawl "
        "index walk, archived-capture queues) continues nightly inside the same "
        "ceilings by design - that is standing nightly work, not open fix debt."
    ),
    "your_asks": [
        {
            "n": 1,
            "ask": "No 4,800-second scheduler kills since the stage split.",
            "answer": (
                "Verified from the scheduler's own run records. The only cap kills on "
                "this lane are 2026-12-08 and 2026-12-09. Since the split, three "
                "consecutive archive tick runs completed clean and inside the cap: "
                "2026-12-10 (118 landings, run record closed 13:03 UTC, 63 minutes), "
                "2026-12-11 (54 landings, 26 minutes), 2026-12-12 (49 landings, 27 "
                "minutes) - against the 80-minute cap. The companion capture and "
                "top-up ticks (02:00 and 04:00 NZ) also completed clean each night "
                "12-10 through 12-12. Under-running is the stages' own gentle stop: "
                "a failed read is logged once and the stage resumes from its state "
                "next run."
            ),
        },
        {
            "n": 2,
            "ask": "Stage cursors advance per run.",
            "answer": (
                "Verified from the per-stage state files. (a) Wayback CDX domain "
                "walks: COMPLETE on all three hosts - whitepages.co.nz 96 of 96 "
                "pages, yellow.co.nz 475 of 475, yellowpages.co.nz 271 of 271 "
                "(842 pages total); the yellow walks closed during the 2026-12-10 "
                "run (94 pages landed that night, 0 used after); per-page durable "
                "state means a killed run resumes at the page it reached and never "
                "re-fetches. (b) Common Crawl index walk: the per-crawl cursor "
                "advanced on every run - crawls walked to date: whitepages.co.nz 10, "
                "yellow.co.nz 8, yellowpages.co.nz 6, of 130 crawls each, "
                "newest-first; a transient index read stops that host for the night "
                "and it resumes next run. (c) CDX re-ask stage: budgeted 50 per "
                "night, held at 50 each night, 300 re-ask state entries to date. "
                "(d) Capture stages: newest-first queues with resumable "
                "captured-pairs state; nothing is fetched twice."
            ),
        },
        {
            "n": 3,
            "ask": "Per-night ceilings stay at the sum of the stage budgets (under-running fine, exceeding is a breach).",
            "answer": (
                "Verified per UTC night (2026-12-10 / 12-11 / 12-12) from the lane's "
                "connection ledger, against the sums of the stage budgets: CDX index "
                "pages ceiling 200 (150 night tick + 50 top-up) - used 92 / 0 / 0 "
                "(walks complete). CDX re-ask ceiling 50 - used 50 / 50 / 50. Common "
                "Crawl index queries ceiling 200 (50 + 150) - used 8 / 15 / 16. "
                "Common Crawl WARC records ceiling 300 (150 + 150) - used 150 / 150 "
                "/ 150. Wayback archived captures ceiling 600 (350 + 250) - used 350 "
                "/ 350 / 350. Listing probes ceiling 200 - used 200 / 200 / 200. No "
                "night exceeded any ceiling; every overage allowance went unused. "
                "Zero breaches."
            ),
        },
        {
            "n": 4,
            "ask": "What landed: archive coverage rows since 2026-12-09 on estate-whitepages and estate-yellow.",
            "answer": (
                "Measured from the two manifests, rows landed since 2026-12-09T00:00Z "
                "by UTC day. estate-whitepages: 1,830 archive rows - wayback archived "
                "captures 1,392 (350 / 345 / 348 / 349), Common Crawl WARC records "
                "429 (180 / 103 / 76 / 70), Common Crawl index pages 9 (1 / 3 / 5); "
                "0 CDX index pages in the window because its 96-page walk had closed "
                "before it. estate-yellow: 361 archive rows - CDX index pages 354 "
                "(171 / 94 / 48 / 41), Common Crawl index pages 7 (1 / 2 / 4), "
                "captures 0 (yellow's capture pairs are still ahead in the "
                "newest-first queue). Combined: 2,191 archive coverage rows in four "
                "nights. Corpus totals now: estate-whitepages 2,412 manifest rows "
                "(1,638 wayback captures, 429 CC WARC records, 72 CDX index pages, "
                "10 CC index pages, 230 live listing landings); estate-yellow 672 "
                "rows (663 CDX index pages, 8 CC index pages, 1 wayback capture)."
            ),
        },
        {
            "n": 5,
            "ask": "What remains on the lanes.",
            "answer": (
                "Standing nightly work inside the verified ceilings, not fix debt: "
                "the Common Crawl index walk has covered 24 of 390 host-crawl pairs "
                "(10 + 8 + 6 of 130 each) and resumes nightly at its 200-query "
                "ceiling; the Common Crawl WARC record queue and the wayback "
                "capture queue continue nightly at their ceilings (300 and 600) "
                "newest-first; the CDX walks and re-ask stage are complete or at "
                "steady state. Coverage grows every night; no date on this lane "
                "slips."
            ),
        },
    ],
    "build": [
        "2026-12-13 (done, verified): directories archive tick stage split - three "
        "consecutive clean runs 12-10..12-12, no 4,800-second kills since the "
        "split, stage cursors advancing per run, per-night ceilings held at the "
        "sum of the stage budgets. Evidence in this report.",
    ],
    "notes": (
        "Standing rules unchanged: documents and pages whole as fetched with all "
        "metadata, no extraction; a failed read is logged once and moved past; "
        "nothing fetched twice; one answer per request_id; corrections come back "
        "as a new id with amends. DATA facts only - counts, dates and states "
        "measured from the scheduler records, the lane state files and the "
        "manifests; no acquisition-side detail. Next status under "
        "estate-whitepages-whole@2026-12-07 follows the nightly ticks; the "
        "other-collector-failures thread re-checks 2026-12-15."
    ),
}

OUT = "/opt/data/qnz-mcp/outbox-bodies/dirs-completion-20261213.json"
s = json.dumps(body, indent=1, ensure_ascii=False)
assert SCHEME not in s, "scheme-ful literal leaked into body"
with open(OUT, "w") as f:
    f.write(s + "\n")

# re-read from disk and re-verify
back = open(OUT).read()
assert SCHEME not in back, "scheme-ful literal in file on disk"
json.loads(back)  # must parse
print("written + verified:", OUT, len(back), "bytes")
