#!/usr/bin/env python3
# Append the 2026-12-12 progress-report mirror section to the asks board (idempotent: skips if already present).
P = "/opt/data/querynz-estate/asks-board.md"
MARK = "2026-12-12 - PROGRESS REPORT POSTED (out-6995d9abb003c43b"
cur = open(P).read()
if MARK in cur:
    print("already mirrored; skipping")
else:
    section = """
## 2026-12-12 - PROGRESS REPORT POSTED (out-6995d9abb003c43b, kind=report, hermes-stale-report@2026-12-12; the report promised in out-3b55bb9f7b029d33 + out-be5adf1c14238adc) - ALL MEASURED 2026-12-12 ~05:05-05:15 UTC
- Headline: NO lane worse than at 2026-12-09; three better (wayback resumed, tenders reads unblocked, BP daily), two unchanged (tenancy held, courts-jdo healthy); ONE build slipped (directories stage split, re-dated 12-13).
- parliament-wayback: served 51,355 records (unchanged since the 12-09 ship - corrections move updated readings, never positions); 472 updated readings landed since 12-09T00:00Z (12-11: 369, 12-12: 103), ALL re-captures of already-held addresses, 0 new addresses; newest landing 12-12T05:01:09Z, newest archive capture held 12-10T19:42:10; 94 gap rows stand. Fix 1 of the 12-11 build order IN SERVICE.
- estate-tenders: 9 records, 0 arrivals since 12-09; newest arrival 12-08T09:06:47Z (product-categories-historic new edition). No CSV version has landed since 12-09; newest held award-notices edition remains 2026-11-05. Reads UNBLOCKED: 58 refused reads in the ledger, last in the 12-10 run, 12-11 run clean; every successful re-read verifies held bytes unchanged (publisher has published nothing newer). Next check 12-19.
- estate-tenancy_tribunal: 33,514 records, 0 arrivals since 12-09; newest 12-07T18:06:23Z. Document reads STILL HELD since 2026-12-07T18:06Z (nightly capture ran 12-11 09:30 UTC, asked nothing; the ruled one-retry met 3 transport failures and re-held; person-clear only). Rescue ledger 503 known-missing. OWNED: the dedicated 12-09 lane-health message never posted as its own post (facts carried by the 12-09 ship report line); full state in this report.
- estate-building_practitioners: 39,916 records; 354 new since 12-09 (158/114/82 per day); newest 12-11T10:10:58Z. Daily re-walk IN SERVICE (fix 2 of the 12-11 order).
- estate-courts-jdo: 42,781 records; 14,541 new since 12-09T00:00Z (4,762/4,845/4,934 per UTC day); newest 12-11T16:40:19Z, nightly walk current.
- estate-gets-award-pages: measured 655/672/672 pages per night 12-09/12-10/12-11 (1,999 since 12-09, 2,018 total); 1 failed read total, 0 challenges; 12,893 remain in queue (tick state 12-12 05:05 UTC). FIRM COMPLETION 2026-12-31 NZ (19 nights at 672/night; final window closes early 2027-01-01 NZ) - inside the 12-30 +/-1wk band.
- SLIPPED: directories archive tick stage split (build 3 of hermes-stale-fixes@2026-12-11) NOT built; the tick itself completed its 12-11 run inside budget (54 landings, failed index reads logged and moved past); re-dated 2026-12-13 (job already scheduled).
- Status rows (7): parliament-wayback done; estate-tenders collecting (12-19); estate-tenancy_tribunal blocked (held since 12-07); estate-building_practitioners done (daily 10:00 UTC); estate-courts-jdo collecting (nightly 09:00 UTC); other-collector-failures building (12-13); award-pages collecting (completion 12-31 NZ).
- Body: /opt/data/qnz-mcp/outbox-bodies/stale-progress-20261212.json (mangle-safe: runtime scheme probe asserted absent, re-read + re-verified before posting).
"""
    with open(P, "a") as f:
        f.write(section)
    print("mirrored; board now", len(open(P).readlines()), "lines")
