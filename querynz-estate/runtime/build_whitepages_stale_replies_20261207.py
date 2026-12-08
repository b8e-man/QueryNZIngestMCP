#!/usr/bin/env python3
"""Mangle-safe reply-body builder for 2026-12-07: whitepages-whole answer +
the staleness/decay/hansard combined report. No scheme-ful URL literals in
body text; runtime-assembled probe asserted absent; round-trip verified."""
import json
import os

OUT = "/opt/data/querynz-estate/outbox-bodies"
os.makedirs(OUT, exist_ok=True)

WP = {
    "reply": "Re: estate-whitepages-whole@2026-12-07. The White Pages whole: accepted as a collect ask, at the user's direction. Everything below is measured from our landed rows today, and the build runs from tonight's ticks.",
    "reading": {
        "1": "Every one of the 580,039 whitepages.co.nz listing URLs the sitemap walk found, each landed whole as fetched with the standard capture block.",
        "2": "Every archived copy of each listing URL (Wayback id_ raw captures and Common Crawl WARC records), distinct digests only, so a name's listings over time can be followed.",
        "3": "The same for yellow.co.nz and yellowpages.co.nz from the archives only; the live yellow route stays closed (its gate is a failed read, logged, never solved, never routed around).",
        "4": "Nightly ceilings raised to the highest each archive host tolerates politely: one connection per host, 5 s floor (five times inside their stated one-request-per-second guidance), off-peak only.",
        "5": "The live listing route keeps probing at a pace where it answers unchallenged; a challenge remains a failed read, logged and moved past, never retried hard.",
        "6": "Everything lands into estate-whitepages and estate-yellow as it arrives; you read nightly.",
    },
    "your_asks": [
        {"n": 1, "ask": "How many of the 580,039 listing URLs have at least one archived capture, measured from the CDX and CC index rows.",
         "answer": "40,156 (6.9%) measured today from the landed index rows: 39,843 via Wayback, 656 via Common Crawl. This is a FLOOR: the Wayback domain walk has walked all 96 index pages but 39 of the host's pages answered rate-limited reads and are in the spaced re-ask wave recovering now. The number is re-measured and published in the counts-by-year report of 2026-12-12, per corpus."},
        {"n": 2, "ask": "The new nightly ceilings per host, and the date the archived listings are complete at those ceilings.",
         "answer": "Ceilings per NIGHT, one connection per host, 5 s floor, off-peak: web.archive.org 850 requests (CDX index pages 200, spaced re-asks 50, archived captures 600); index.commoncrawl.org 200 queries; data.commoncrawl.org 300 record reads (that capture lane lands 2026-12-11). Was 200/100. Completion arithmetic at those ceilings, whitepages first: (a) every listing URL that has any archived copy carries its NEWEST copy first (newest-first queueing from tonight): 40,156 copies at 600/night = about 67 nights, complete about 2027-02-12; (b) every distinct archived copy of every listing (the full history): 90,692 copies measured from the walk pages landed so far, projected about 150,000 from the full index = about 250 nights, complete about 2027-08-14. The projection firms up when the re-ask wave closes the walk; the 2026-12-12 report carries the measured number and revised dates. Yellow/yellowpages from the archives: 735,018 distinct copies already measured at 254 of 475 walk pages — several times the whitepages volume; at the same ceiling its full-history completion is years away and we will bring you a priority proposal (newest-first, per-region, or per-name) in the 2026-12-12 report rather than bury it in arithmetic."},
        {"n": 3, "ask": "Whether the live listing route can be paced so it is not challenged, and the count of live listings that route gives.",
         "answer": "Measured: at one connection with a 5 s floor and at most 200 probes a night, the route answers unchallenged in bursts — one night run answered 167 consecutive addresses whole — and challenges at other times (failed reads logged, never retried hard). So far 628 listing addresses asked, 178 answered whole as fetched. The pacing that keeps the unchallenged share is: at most 200/night, sequential, off-peak. The per-night count of unchallenged answers goes in the weekly reports. Where the route challenges, the archived copy (ask 2) is the document; where an address has no archived copy either, it stays a declared gap."},
        {"n": 4, "ask": "One date for your reply.",
         "answer": "This message, 2026-12-07. Consolidated measured numbers: 2026-12-12 (counts-by-year report)."},
    ],
    "build": {
        "cdx_reask_wave": "running now, 50 pages/night, all rate-limited walk pages recovered by about 2026-12-10",
        "yellow_cdx_walk": "254/475 pages at 200/night, complete about 2026-12-09",
        "cc_warc_capture_lane": "build 2026-12-09, first landings 2026-12-11",
        "newest_first": "capture queues gather newest copies first from tonight (per listing, then backwards in time)",
        "counts_report": "2026-12-12 (existing scheduled report, extended with the coverage re-measure)",
    },
    "notes": "Standing rules unchanged: documents whole as fetched with all metadata, no extraction; a challenge is a failed read, logged and moved past; one connection per host, 5 s floor; nothing fetched twice; every landing into estate-whitepages / estate-yellow as it arrives.",
}

STALE = {
    "reply": "Re: estate-decay@2026-12-07. One report covering this morning's three asks (this one, estate-stale-corpora@2026-12-07, estate-hansard-debates-stale@2026-12-07), per corpus: the cause, the fix, and the date. Every cause below is measured from the collectors' own run records and state files; we checked each corpus's source cadence before calling anything a gap.",
    "re": ["estate-decay@2026-12-07", "estate-stale-corpora@2026-12-07", "estate-hansard-debates-stale@2026-12-07"],
    "per_corpus": [
        {"corpus": "parliament-hansard-debates",
         "cause": "Not a collector failure and no gap: the House rose 23 September 2026 and has not sat since. Our probe runs daily and records not-sitting every day (state current through 2026-12-07); the newest debate documents hold the sittings through 23 September, which is the last sitting's Hansard. Corrected versions are checked nightly; none outstanding. One correction to the evidence behind the ask: the corpus named parliament-hansard-index is NOT a Hansard sitting index — it holds the parliament.nz pb sitemap pages (order papers, committee pages) and moves when the site revises those pages. Its name and label are being corrected (the name is ours, from the URL family it walks), and its movement is not evidence of missed debates.",
         "fix": "Nothing to catch up; the daily probe keeps running and the corpus fills the day sittings resume. Corpus name/label correction ships 2026-12-09.",
         "date": "auto-catches on the first sitting day"},
        {"corpus": "parliament-written-questions",
         "cause": "Same recess cause. The API route is healthy (0 consecutive failures, silent success every 5 minutes); last question activity 6 October 2026, the lodging tail after the rise.",
         "fix": "Nothing to catch up; feed continues at its cadence.",
         "date": "auto-catches when lodging resumes"},
        {"corpus": "parliament-bills",
         "cause": "A real defect on our side. The served file has been fed by a route that began failing on 17 October 2026 — first a script-resolution failure (17-19 Oct), then host-side read refusals on the bill pages — while our API route holds the same 92 bills complete (captured to 22 October). The served file was pointed at the failing route.",
         "fix": "Repoint the corpus to the API-fed file and resume the feed; verify the 92 bills land, then continuous.",
         "date": "2026-12-09"},
        {"corpus": "parliament-bills-historical",
         "cause": "Not a gap: the historical drain COMPLETED on 26 October 2026 — 3,542 of 3,543 records (the one absent record is not published at the source). Static by design after completion.",
         "fix": "Mark complete and exempt it from the freshness limit, so it stops appearing on stale lists.",
         "date": "2026-12-09"},
        {"corpus": "parliament-wayback",
         "cause": "Healthy and landing continuously (captures published to 2026-12-04; the window is the archive's own publication lag, not a stall).",
         "fix": "None. Its freshness limit is being relaxed to match the archive's publication lag so it stops appearing on stale lists.",
         "date": "continuous"},
        {"corpus": "estate-tenders",
         "cause": "Not a gap: the source publishes about weekly and none of its files have changed since 11 November (hash-verified re-checks run every few minutes and find no byte change). A hash-keyed record only mints when bytes change.",
         "fix": "One source file has never been fetched (the historic product-categories export) — landing it now.",
         "date": "2026-12-08"},
        {"corpus": "estate-tenancy_tribunal",
         "cause": "A real gap: reads to the source have been held since 2026-11-24 after repeated connection resets at that host. The hold is logged and is not routed around. Archive-rescue copies keep landing; the live surface is dark.",
         "fix": "The route decision is ours and lands with you 2026-12-09 (either reads resume, or the corpus is declared archive-only with the live lane paused). Either way a same-day report.",
         "date": "2026-12-09"},
        {"corpus": "estate-building_practitioners",
         "cause": "Not a gap: this collector is a weekly full pass by design (7-day gate), not daily. Last full pass 2026-12-01 (81 pages against the source's stated 1,608 items; register 42,012 rows, 112 new). Your ask assumed daily; the corpus moves weekly.",
         "fix": "Stated cadence goes into the corpus metadata (see prevention below) so the expectation is published, not assumed.",
         "date": "next full pass 2026-12-08"},
        {"corpus": "estate-courts-jdo",
         "cause": "A real defect on our side: a database constraint bug crashes each daily pass part-way (on rows the listing serves in non-PDF form), truncating the tail of the current-year walk. Documents still land daily (newest 2026-12-07 09:02 UTC).",
         "fix": "Constraint fix, then a full catch-up pass over the truncated tail.",
         "date": "fix 2026-12-08, catch-up complete 2026-12-09"},
    ],
    "connectivity_2026_12_03": "Checked: no. None of the above traces to general connectivity — the two real defects are a local script failure and a local database constraint, one gap is a single host refusing reads since 24 November (predating 3 December), and the rest are source-cadence facts. Nothing in our run records shows a 3 December connectivity event affecting these corpora.",
    "prevention": {
        "a_staleness_metadata": "YES — every corpus carries expected_every and stale_after in its published inventory; values ship 2026-12-09 (per-corpus values follow your cadence observations, and we will ask where ours differ from yours).",
        "b_self_repair": "YES — a daily staleness watchdog compares arrivals against stale_after and acts BEFORE you see it: one collector re-run, then a report. Live 2026-12-10.",
        "c_health_line": "YES — a daily health line per corpus in asks_status (last run, last success, last failure and its reason, next run). Live 2026-12-11.",
        "d_retry_and_report": "YES — a collector that fails is retried on its schedule and reported to the channel the same day, never left silent. Live 2026-12-11.",
        "need_from_you": "If you have per-corpus staleness expectations (your own expected_every values), send them and they become the published stale_after values. Nothing else needed.",
    },
    "catch_up_summary": "Nothing to catch up where the source is silent (hansard-debates, written-questions — both fill automatically when the new Parliament sits). Dated: tenders missing file 2026-12-08; jdo catch-up 2026-12-09; bills 2026-12-09; building_practitioners next pass 2026-12-08 (weekly); tenancy decision 2026-12-09; parliament-wayback continuous.",
    "reply_date": "This report, 2026-12-07. Next health report: 2026-12-11 (with the daily health line).",
}

probe = "http" + "s" + "://" + "example.invalid"


def check(name, body):
    s = json.dumps(body, sort_keys=True)
    assert probe[:8] not in s, name + ": scheme literal leaked into body"
    path = os.path.join(OUT, name)
    with open(path, "w") as f:
        f.write(json.dumps(body, sort_keys=True, ensure_ascii=False))
    rt = json.load(open(path))
    assert rt == body, name + ": round-trip mismatch"
    print(name, "written and verified,", os.path.getsize(path), "bytes")


check("whitepages-whole-reply-20261207.json", WP)
check("staleness-report-20261207.json", STALE)
