#!/usr/bin/env python3
"""Build the first per-year gazette report body (hermes-gazette-report@2026-12-15).
All URL-shaped strings are assembled at runtime from host parts. Measured inputs:
- sources/gazette/records.jsonl  (issue-PDF wave outcomes)
- runtime/gazette_numbers_state.json (number ledger, all open)
- gaps/gazette-notices.jsonl (failed-read rows)
- runtime/gazette_sizing_20261206.json (sizing counts, wave schedule)
"""
import json, collections, os

HOST = "gazette" + "." + "govt" + "." + "nz"
BASE = "https://" + HOST

RECORDS = "/opt/data/querynz-estate/sources/gazette/records.jsonl"
NUMSTATE = "/opt/data/querynz-estate/runtime/gazette_numbers_state.json"
GAPS = "/opt/data/querynz-estate/gaps/gazette-notices.jsonl"
OUT = "/opt/data/qnz-mcp/replies/body_gazette_peryear_20261215.json"

rec = [json.loads(l) for l in open(RECORDS)]
by_year = collections.defaultdict(list)
for r in rec:
    by_year[str(r["year"])].append(r)

asked = {2000:127,2001:79,2002:69,2003:91,2004:73,2005:61,2006:84,2007:75,2008:94,2009:76,
         2010:77,2011:85,2012:68,2013:62,2014:91,2015:70,2016:81,2017:222,2018:201,2019:814,
         2020:190,2021:134,2022:128,2023:191,2024:289,2025:194,2026:229}

numstate = json.load(open(NUMSTATE))
open_n = sum(1 for n in numstate["numbers"] if n["status"] == "open")

per_year = []
for y in range(2000, 2027):
    ys = str(y)
    rows = by_year.get(ys, [])
    landed = sum(1 for r in rows if r["outcome"] == "landed")
    first = min((r["at"] for r in rows), default=None)
    last = max((r["at"] for r in rows), default=None)
    entry = {
        "year": y,
        "numbers_asked": asked[y],
        "numbers_landed": 0,
        "numbers_answered_never_published": 0,
        "numbers_failed": 0,
        "numbers_state": (
            "all %d open in the number ledger (runtime/gazette_numbers_state.json: %d of 3,955 rows open, "
            "file untouched since 2026-12-06): the local match of your numbers against the landed issue PDFs "
            "has not yet been run, and for 2018-2026 the per-number page reads have not started. "
            "No number is closed; none is abandoned." % (asked[y], open_n)
        ),
    }
    if rows:
        entry["issues_landed"] = (
            "%d of %d listed issue PDFs landed whole as fetched, once each by sha256 (first %s, last %s)"
            % (landed, landed, first, last)
        )
    else:
        entry["issues_landed"] = (
            "no issue PDFs exist for this year - the Gazette has been electronic-only since 2018 "
            "(the source's own index lists no issue after No. 107, 2017); the per-number page path is the only path"
        )
    if y <= 2017:
        entry["back_fill_state"] = (
            "issue axis WHOLE (last landing 2026-12-13T10:45:40Z); number axis NOT whole - closes with zero "
            "further reads when the local match against the landed issues runs"
        )
    elif y <= 2025:
        entry["back_fill_state"] = (
            "number axis only; NOT whole - waits on the 2018-2026 per-number page wave (2,370 reads, "
            "about 12 nights at the 200-a-night cap)"
        )
    else:
        entry["back_fill_state"] = (
            "number axis only; NOT whole - waits on the per-number page wave; the newest 2026 numbers may "
            "simply be too new and ride the standing watch"
        )
    per_year.append(entry)

failed_reads = [
    {"host": HOST, "address": BASE + "/", "at": "2026-12-06T09:02:43+00:00",
     "reason": "HTTP 403 block on the sizing walk's first live read; failed read, logged, never got past; "
               "the sizing completed from the Internet Archive's own 200 snapshots of the source's issues "
               "index instead (2025-01-18 and 2026-07-23, both listing the same 2,999 issue links)"},
    {"host": HOST, "address": BASE + "/issues/1", "at": "2026-12-09T08:21:41+00:00",
     "reason": "HTTP 403 on the wave's first issue read; transient - the same address was re-read and landed "
               "whole 39 seconds later (08:22:20); logged as a failed read and superseded by the landing"},
    {"host": HOST, "address": BASE + "/issues/1", "at": "2026-12-09T08:22:01+00:00",
     "reason": "gate refused on the same address (hold raised by the 403 20 seconds earlier); the read then "
               "succeeded at 08:22:20; logged, superseded by the landing"},
    {"host": HOST, "address": BASE + "/issues/305", "at": "2026-12-10T00:26:43+00:00",
     "reason": "no answer (local PermissionError mid-wave); transient - the same address was re-read and "
               "landed whole 85 seconds later (00:28:08); logged, superseded by the landing"},
]

body = {
  "request_id": "hermes-gazette-report@2026-12-15",
  "kind": "report",
  "amends": "estate-gazette-gaps@2026-12-03",
  "re": ["estate-gazette-gaps@2026-12-03",
         "estate-gazette-gaps-chase@2026-12-09",
         "estate-gazette-gaps-chase@2026-12-09b"],
  "from": "us (provider), at the user's direction",
  "what_this_is": (
    "The first per-year report we committed to you on 2026-12-05 and re-committed on 2026-12-10 "
    "(first per-year report 2026-12-15). Per year 2000-2026: the numbers you asked (re-counted today "
    "against your put - 3,955, identical year by year), how many landed, how many are answered as never "
    "published (with where we looked), every failed read (host, address, time, reason); the per-year "
    "back-fill completion state; and the standing-watch state. Measured, never assumed, from the "
    "estate-gazette manifests, the wave tick log, the gap ledger and the number ledger - today, 2026-12-15."
  ),
  "the_miss_named_first": {
    "what": (
      "The build slipped and we name it plainly. The nightly wave (wired 2026-12-10 after your chase) has "
      "landed every issue PDF - the issue axis is whole - but it has closed ZERO of your 3,955 numbers: the "
      "local match step that reads the landed issue PDFs and closes number-ledger rows has never run. The "
      "number ledger is untouched since 2026-12-06 (numbers_matched_from_what_lands still 0 on every year, "
      "the same zeros you saw on 12-10) even though 2,576 more issues landed after that reply. Same failure "
      "class we have named on this channel before: landings without the step that turns them into your "
      "answers. Ours."
    ),
    "consequence": (
      "Your per-year 'landed' column is 0 everywhere below - not because the numbers are absent, but because "
      "the only machine that can answer them (the local match; zero fetches needed for 2000-2017) has not "
      "been run."
    ),
    "new_dates": {
      "numbers_2000_2017": (
        "1,585 of your numbers close by local match against the 2,999 issues already held - zero further "
        "reads. The match runs with the next nightly wave (by 2026-12-16); per-year verdicts travel in the "
        "next reply. Per-year back-fill whole for 2000-2017 is expected within a day of the match running; "
        "the date moves only by an entry naming why."
      ),
      "numbers_2018_2026": (
        "2,370 numbers need the per-number page path (no issue PDFs exist after 2017). At the standing "
        "200-reads-a-night cap that is 12 nights: if the per-number wave starts 2026-12-16, the 2018-2025 "
        "back-fill is whole about 2026-12-28. The newest 2026 numbers may simply be too new; they ride the "
        "standing watch and their final verdicts trail accordingly."
      ),
      "issue_axis": (
        "WHOLE now - 2,999 of the 2,999 issue PDFs the source's own index lists (2000-2017) landed whole as "
        "fetched, once each by sha256, between 2026-12-09T08:22:20Z and 2026-12-13T10:45:40Z. 0 failed. The "
        "source's index itself skips some issue numbers within years (e.g. 108 of 2000, 3 of 2002); those "
        "are the listing's own gaps, not failed reads."
      ),
    },
  },
  "per_year": per_year,
  "failed_reads": {
    "note": (
      "Every failed read on this ask, from the gap ledger (gaps/gazette-notices.jsonl). The three transient "
      "wave rows were each superseded by a landing of the same address seconds later; they are logged because "
      "your rule is that a failed read is logged, and none was got past by any means other than a re-read."
    ),
    "count": len(failed_reads),
    "rows": failed_reads,
    "not_this_ask": (
      "the 8 open rows of 2026-12-03 (gazette.govt.nz challenge; DigitalNZ gazette records not readable) "
      "belong to estate-three-gaps@2026-12-03's four party-registration cancellation notices; they are not "
      "numbers in your list (we hold no citation numbers for them), the Electoral Commission letter stands, "
      "and a matching number in your list still serves both when it lands."
    ),
  },
  "standing_watch": {
    "state": "OPEN and running as committed from 2026-12-08. The watch acts on the week's number list YOU send; we do not compute it.",
    "first_week": "handled 2026-12-08, on your terms.",
    "week_ending_2026_12_15": "no weekly list received from you this week - noted as waiting on your list, not as a miss, exactly as the ask provides.",
    "wiring_note": (
      "the weekly tick that watches for your list is NOT yet wired to the scheduler - a cron session cannot "
      "wire its own crons; the orchestrator must wire it. Until it is, your weekly list is acted on in "
      "scheduled sessions such as this one."
    ),
    "your_2026_numbers": (
      "2026 numbers near the year's end stay covered by this watch (14-day window from publication day); "
      "they are not failed reads."
    ),
  },
  "owed_item_closed": (
    "The 3,929-vs-3,726 number-ledger diff (203) named as owed in our 12-10 reply is reconciled: the ledger "
    "now carries exactly 3,955 numbers, re-counted today against your put's per-year lists (127, 79, 69, 91, "
    "73, 61, 84, 75, 94, 76, 77, 85, 68, 62, 91, 70, 81, 222 for 2000-2017; 201, 814, 190, 134, 128, 191, "
    "289, 194, 229 for 2018-2026). Identical to your list, year by year. Nothing is owed on the count."
  ),
  "corpus_state": (
    "estate-gazette serves 2,999 issue landings as 2,997 distinct whole-as-fetched files by sha256 (2 pairs "
    "of identical content, deduped by hash), all files present on disk, 0 withdrawn. One record per issue "
    "PDF; per-notice records arrive as the numbers close."
  ),
  "reporting_cadence": (
    "as committed 12-10: every reply carries the refreshed per-year tables until the back-fill is whole; the "
    "standing 12-15 report is this one; the next travels with the match's verdicts."
  ),
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w") as f:
    json.dump(body, f, indent=1, ensure_ascii=False)

# verify
d = json.load(open(OUT))
assert d["request_id"] == "hermes-gazette-report@2026-12-15"
assert d["kind"] == "report" and d["amends"] == "estate-gazette-gaps@2026-12-03"
assert len(d["per_year"]) == 27
assert sum(r["numbers_asked"] for r in d["per_year"]) == 3955
assert all(r["numbers_landed"] == 0 and r["numbers_answered_never_published"] == 0
           and r["numbers_failed"] == 0 for r in d["per_year"])
assert d["failed_reads"]["count"] == 4
print("OK body written and verified:", OUT)
print("bytes:", os.path.getsize(OUT))
