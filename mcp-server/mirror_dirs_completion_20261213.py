#!/usr/bin/env python3
# Append the 2026-12-13 directories staged-completion mirror section to the asks board
# (idempotent: skips if already present).
P = "/opt/data/querynz-estate/asks-board.md"
MARK = "2026-12-13 - DIRECTORIES STAGED COMPLETION POSTED (out-e3b88592cce3118f"
cur = open(P).read()
if MARK in cur:
    print("already mirrored; skipping")
else:
    section = """
## 2026-12-13 - DIRECTORIES STAGED COMPLETION POSTED (out-e3b88592cce3118f, kind=report, hermes-dirs-completion@2026-12-13; the staged completion committed in out-3b55bb9f7b029d33 section other-collector-failures: "staged completion 2026-12-13") - ALL MEASURED 2026-12-13 05:00-05:15 UTC
- VERDICT: the archive tick stage split (build 3 of hermes-stale-fixes@2026-12-11) is IN SERVICE and verified on three consecutive nights. No 4,800 s scheduler kills since the split (only kills ever on this lane: 12-08 + 12-09); tick B runs completed 63 min (12-10, 118 landings), 26 min (12-11, 54), 27 min (12-12, 49) against the 80-min cap; ticks C+D clean each night too.
- Stage cursors advance per run: CDX domain walks COMPLETE (whitepages.co.nz 96/96, yellow.co.nz 475/475, yellowpages.co.nz 271/271; yellow walks closed in the 12-10 run); CC index walk cursors advance every run (crawls walked to date 10/8/6 of 130 each, newest-first, gentle stop on transient index reads, resumes nightly); CDX re-ask 50/night held, 300 state entries; capture stages newest-first with resumable captured-pairs state, nothing fetched twice.
- Per-night ceilings = SUM of stage budgets, verified per UTC night 12-10/11/12 from runtime/directories_connections.jsonl: CDX pages 200 (150+50) used 92/0/0; re-ask 50 used 50/50/50; CC index 200 (50+150) used 8/15/16; CC WARC records 300 (150+150) used 150/150/150; wayback captures 600 (350+250) used 350/350/350; listing probes 200 used 200/200/200. ZERO breaches; under-running only.
- Archive coverage rows landed since 2026-12-09T00:00Z (manifests, by UTC day): estate-whitepages 1,830 (wayback captures 1,392 = 350/345/348/349; CC WARC 429 = 180/103/76/70; CC index pages 9 = 1/3/5; CDX 0 - walk closed pre-window); estate-yellow 361 (CDX index pages 354 = 171/94/48/41; CC index pages 7 = 1/2/4; captures 0 - yellow pairs still ahead in queue). Combined 2,191.
- Corpus totals now: estate-whitepages 2,412 manifest rows (1,638 wayback captures, 429 CC WARC, 72 CDX index pages, 10 CC index pages, 230 live listings); estate-yellow 672 rows (663 CDX index pages, 8 CC index pages, 1 wayback capture).
- Standing nightly work (not fix debt): CC index walk 24/390 host-crawl pairs done, resumes at 200-query ceiling; CC WARC queue (300/night) + wayback capture queue (600/night) continue newest-first.
- Status rows: estate-stale-corpora@2026-12-07 / other-collector-failures done (next 2026-12-15); estate-whitepages-whole@2026-12-07 / wayback-captures-newest-first collecting (next 2026-12-14).
- Body: /opt/data/qnz-mcp/outbox-bodies/dirs-completion-20261213.json (mangle-safe: runtime scheme probe asserted absent, re-read + re-verified before posting).
"""
    with open(P, "a") as f:
        f.write(section)
    print("mirrored; board now", len(open(P).readlines()), "lines")
