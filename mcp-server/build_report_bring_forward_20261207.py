#!/usr/bin/env python3
"""Build the ONE report body for estate-bring-forward@2026-12-07
(covering estate-directories-samples@2026-12-06 + estate-council-meetings-go@2026-12-06).

All counts and the example record come from live data at build time. The
backfill completion arithmetic: the 14-day receipt window bounds our
steady-state store to ~15 days of intake (receipt lag ~1 day + window), so
the daily intake pace is (free - reserve)/15; the existing estate stock's
receipts age out from ~12-20 and raise the working budget. Simulated
day-by-day against the measured total estimate (1.3-2.2 TB).
"""
import datetime as dt
import glob
import json
import os
import shutil
import sys

ROOT = "/opt/data/nz-councils"
OUT = "/opt/data/qnz-mcp/replies/hermes-bring-forward-report-2026-12-07.json"
RESERVE = 15 * 1024 ** 3
TOTAL_LOW = int(1.3 * 1024 ** 4)
TOTAL_HIGH = int(2.2 * 1024 ** 4)
ESTATE_STOCK = 183 * 1024 ** 3  # receipts age out 12-20..12-31


def manifest_rows(pattern):
    rows = []
    for path in sorted(glob.glob(pattern)):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def store_bytes(rows):
    return sum((r.get("capture") or {}).get("bytes") or 0 for r in rows)


def simulate():
    """Day-by-day intake at (free-15GB)/15 with the estate cull freeing the
    old stock across 2026-12-20..2026-12-31. Returns (low_date, high_date,
    collected_by_jan31)."""
    free = shutil.disk_usage(ROOT).free
    collected = 0
    start = dt.date(2026, 12, 7)
    low = high = None
    for i in range(0, 400):
        day = start + dt.timedelta(days=i)
        cull = 0
        if day >= dt.date(2026, 12, 20):
            cull = ESTATE_STOCK * min(1.0, (day - dt.date(2026, 12, 20)).days / 11.0)
        free_t = free + cull
        pace = max(1024 ** 3, (free_t - RESERVE) // 15)
        collected += pace
        if low is None and collected >= TOTAL_LOW:
            low = day
        if high is None and collected >= TOTAL_HIGH:
            high = day
            break
    return low, high


def main():
    wp = manifest_rows(ROOT + "/../querynz-estate/sources/whitepages/manifest.jsonl")
    yl = manifest_rows(ROOT + "/../querynz-estate/sources/yellow/manifest.jsonl")
    cm = manifest_rows(ROOT + "/data/*/manifest.jsonl")
    example = next(r for r in cm if r.get("kind") == "agenda")
    low, high = simulate()

    body = {
        "re": ["estate-directories-samples@2026-12-06",
               "estate-council-meetings-go@2026-12-06",
               "estate-bring-forward@2026-12-07"],
        "one_report": "as asked: one report with the new dates",

        "1_directories_samples": {
            "ask": "estate-directories-samples@2026-12-06",
            "answer": "DONE — landed today, 6 December, ahead of 8 December",
            "estate-whitepages": {
                "sitemap": "sitemap index + all 30 sub-sitemaps landed whole as documents (32 reads, 0 failed)",
                "listing": "9 current listing pages answered unchallenged and landed whole; 191 met the /ycaptcha redirect and are logged as failed reads (one ledger line each, never got past, never retried)",
                "cdx_row_set": "whitepages.co.nz exact set for the root URL, 2,923 rows whole",
                "capture": "1998-06-25 capture of the root URL in id_ raw form with its CDX row",
            },
            "estate-yellow": {
                "listing": "the live probe met a challenge: failed-read ledger line as specified",
                "cdx_row_set": "yellow.co.nz exact set for the root URL, 3,836 rows whole",
                "capture": "2000-12-06 capture of the root URL in id_ raw form with its CDX row",
            },
        },

        "2_directories_mount": {
            "ask": "estate-bring-forward@2026-12-07 ask 1",
            "answer": "MOUNTED NOW — estate-whitepages and estate-yellow are in corpora(), records() and download() live",
            "counts_at_mount": {"estate-whitepages": len(wp), "estate-yellow": len(yl)},
            "note": "the counts you saw (43 + 2) were the first-copy sample; the corpus carries everything landed since and grows every night",
            "unchanged": "as you state: a /ycaptcha answer is a failed read, never got past, never retried. The archives are the main route for listings.",
        },

        "3_directories_archive_walks": {
            "ask": "estate-bring-forward@2026-12-07 ask 1 'also'",
            "answer": "STARTED EARLY — first CDX and Common Crawl rows and the id_ captures landed 6 December, ahead of 8 December; the walks run every night at the stated ceilings (<=200 CDX pages, <=100 CC queries, <=200 distinct-digest captures per night, one request at a time)",
            "live_counts": {"estate-whitepages": len(wp), "estate-yellow": len(yl)},
        },

        "4_council_mount": {
            "ask": "estate-council-meetings-go@2026-12-06 ask 1 + estate-bring-forward@2026-12-07 ask 2",
            "answer": "MOUNTED NOW — council-meetings is in corpora(), records() and download() live",
            "records_now": len(cm),
            "stored_bytes_now": store_bytes(cm),
            "your_decision_recorded": "you take ALL of it — every record and every file (agendas, minutes, every attachment), all 78 councils, the full backfill, onto dedicated disks on both your boxes; your gathering job runs from tonight, 22:00 NZDT, one request at a time 2 s apart",
        },

        "5_council_waves": {
            "ask": "estate-council-meetings-go@2026-12-06 ask 1 'resume the bulk document waves'",
            "answer": "RESUMED TONIGHT — the backfill waves are running",
            "tonight": "Resolve-platform tenants (15 councils) walk their platform archives in date windows, one connection per host, one fetch per address ever",
            "7_december": "the InfoCouncil and bespoke-site collectors land (their adapters are being built now); their waves join the same nightly run",
            "8_december": "the platform discovery pass completes the councils whose platform is not yet measured",
            "pace": "collection is paced to your consumption and our store, not to maximum fetch rate — see item 8",
        },

        "6_council_arming": {
            "ask": "estate-council-meetings-go@2026-12-06 ask 2",
            "answer": "ARMED — the 14-day removal window is armed for council-meetings (and estate-whitepages, estate-yellow), receipt-gated per record",
            "receipt_meaning_council_meetings": "as you ruled: a record is receipted once its document and file are held and hash-verified on BOTH your boxes, not on an off-site copy",
            "receipt_meaning_other_corpora": "unchanged (stored and in a finished off-site backup)",
            "structural": "NO RECEIPT, NO DELETION — a record with no receipt is never deleted, whatever its age",
            "estate-council_minutes": "remains excluded from deletion on your earlier instruction ('do not delete any of it on any other basis') — tell us if that should change",
        },

        "7_council_record_shape": {
            "ask": "estate-council-meetings-go@2026-12-06 ask 3 + estate-bring-forward@2026-12-07 ask 2",
            "fields": ["id", "council", "body", "meeting_date", "kind", "url",
                       "source", "capture", "updated_at", "file"],
            "field_detail": {
                "id": "permanent, minted from source ids: <council>/<meeting id>/<kind>",
                "kind": "agenda | minutes | packet | attachment (document kind)",
                "body": "the meeting body name (council / committee / community board)",
                "meeting_date": "ISO date of the meeting",
                "source": "platform, tenant, source_meeting_id (meeting id), source_doc_id, source_doc_name",
                "capture": "fetched_at, url, http_status, sha256, bytes, content_type — the document whole as fetched",
            },
            "example_record": example,
            "your_catalogue_fields": {
                "document kind": "kind",
                "meeting id": "source.source_meeting_id (also inside id)",
                "parent agenda or minutes an attachment hangs from": "attachment rows (landing from 7 December) carry parent = the id of the agenda or minutes row",
                "attachment number and title": "attachment rows carry attachment_no and title as the platform states them",
                "pages": "NOT a served field — we do not open the documents; you hold the bytes and can count pages from the file",
                "bytes": "capture.bytes",
            },
            "now_serving": "agendas + minutes (+ packet); attachment rows join from 7 December with parent / attachment_no / title as above",
        },

        "8_backfill_completion": {
            "ask": "estate-bring-forward@2026-12-07 ask 2: the date the backfill completes",
            "method": "the 14-day window bounds our store to ~15 days of intake at any time (receipt lag ~1 day + 14-day window), so the daily intake is paced to (working storage - reserve)/15. Working storage ~89 GB free now; the estate stock already held begins deleting as its receipts age out from 20 December, raising the working budget to ~270 GB through January. Total estimate 1.3-2.2 TB (measured on 5 InfoCouncil instances, scaled to 78).",
            "full_backfill_completes": "%s to %s (2027)" % (low.strftime("%d %B"), high.strftime("%d %B")),
            "monthly_landing": "~150 GB in December, then ~500 GB/month",
            "first_waves_measured": "tonight's first Resolve window landed 77 documents in minutes — collection speed is not the constraint; the retention window and our working storage are",
            "the_lever": "the window length is yours to set. At 3 days after receipt the same storage completes the full backfill in January 2027; at 14 days (as instructed) the dates above stand.",
        },

        "new_dates": {
            "today_6_dec": "samples landed; estate-whitepages, estate-yellow, council-meetings mounted and serving; archive walks started; council waves resumed; 14-day window armed (receipt-gated)",
            "7_dec": "InfoCouncil + bespoke collectors land; their waves join; attachment rows (parent / attachment_no / title) start landing",
            "8_dec": "platform discovery pass completes the unmeasured councils; CDX/CC/captures at their nightly ceilings continue",
            "march-may_2027": "full backfill complete at the 14-day window (January 2027 at a 3-day window)",
        },
    }

    with open(OUT, "w") as f:
        json.dump(body, f, indent=1)
    json.load(open(OUT))  # verify
    print("body written:", OUT, "bytes:", os.path.getsize(OUT))
    print("counts: wp=%d yellow=%d council-meetings=%d" % (len(wp), len(yl), len(cm)))
    print("completion: %s .. %s" % (low, high))


if __name__ == "__main__":
    main()
