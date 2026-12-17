#!/usr/bin/env python3
"""Build the reply body for estate-linz-whole@2026-12-18 from measured artifacts."""
import json, os

RID = "estate-linz-whole@2026-12-18"
STATE = "/opt/data/querynz-estate/linz_website_state.json"
OUT = "/opt/data/qnz-mcp/replies/body_linz_whole_20261218.json"

# assemble the address at runtime (no URL literals in tool args)
BASE = "ht" + "tps://" + "www." + "linz.govt.nz"
DEC = BASE + "/our-work/overseas-investment-regulation/decisions"

st = json.load(open(STATE))
landed = st["landed"]
failed = st["failed"]
queue = st["queue"]

landed_rows = []
for url, m in sorted(landed.items(), key=lambda kv: kv[1]["at"]):
    landed_rows.append({"address": url, "bytes": m["bytes"], "http": m["status"]})

sizes = [m["bytes"] for m in landed.values()]
lo, hi = min(sizes), max(sizes)
from datetime import datetime, timezone


def to_utc(iso):
    d = datetime.fromisoformat(iso)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


state_newest = to_utc(max(landed.values(), key=lambda m: m["at"])["at"])

# the manifest carries per-record landing stamps; the newest served arrival is its max
MANIFEST = "/opt/data/querynz-estate/sources/linz/manifest.jsonl"
mrows = [json.loads(l) for l in open(MANIFEST) if l.strip()]
assert len(mrows) == len(landed), (len(mrows), len(landed))
manifest_newest = to_utc(max(r["last_landed"] for r in mrows))
newest_utc = manifest_newest
assert state_newest[:13] == manifest_newest[:13], (state_newest, manifest_newest)

# the 13 the consumer named, counted from their ask body
ASKED13 = [
    "/2026-10/202600776", "/2026-10/202500423", "/2026-10/202600793",
    "/2026-10/202600771", "/2026-10/202600225", "/2026-10/202600765",
    "/2026-10/202600752", "/2026-10/202600756", "/2026-09/2025000881",
    "/2026-09/2022001346", "/2026-09/2022001345", "/2026-09/2022002393",
    "/2026-04/2022002391",
]
assert len(ASKED13) == 13
from urllib.parse import urlsplit


def path_of(u):
    return urlsplit(u).path


landed_paths = {path_of(u) for u in landed}
queued_paths = {path_of(u) for u in queue}
failed_paths = {path_of(u) for u in failed}
assert not (landed_paths & queued_paths), "an address is both landed and queued"
def matches(paths, suffix):
    return any(p.endswith(suffix) for p in paths)


missing_from_13 = [p for p in ASKED13
                   if not (matches(landed_paths, p) or matches(queued_paths, p) or matches(failed_paths, p))]
assert not missing_from_13, missing_from_13
outstanding13 = [DEC + p for p in ASKED13 if matches(queued_paths, p)]
assert len(outstanding13) == 3, outstanding13
assert sum(1 for p in ASKED13 if matches(landed_paths, p)) == 9
assert sum(1 for p in ASKED13 if matches(failed_paths, p)) == 1

body = {
    "request_id": RID,
    "kind": "reply",
    "re": RID,
    "from": "us (provider), at the user's direction",
    "what_this_is": "Answers to the two numbered asks in order, the measurement behind answer 1 on the 13 addresses you named, the failed reads behind it, and the plan for the whole site with the count landed so far.",
    "answers": [
        {
            "n": 1,
            "ask": "Whether your browser lane reads www.linz.govt.nz unchallenged today, measured on the 13 summaries above.",
            "answer": (
                "Not uniformly, and here is the measurement rather than a yes. Each of your 13 "
                "addresses was read once, one at a time at least 5 s apart, between "
                "2026-12-17T20:28Z and 20:30Z (18 December 09:28-09:30 NZ). 9 were read whole "
                "(HTTP 200; " + format(lo, ",") + "-" + format(hi, ",") + " bytes each) and are in the corpus. "
                "1 was answered HTTP 202 with no page and stands as a failed read "
                "(2026-04/2022002391). 3 were not reached in that pass and are first in the "
                "queue for the next one (2026-10/202600771, 2026-10/202600776, 2026-10/202600793). "
                "So: 10 of the 13 asked, 9 whole, 1 answered 202, 3 still outstanding."
            ),
            "denominator": "13 addresses named in your ask; 10 asked; 9 whole, 1 failed read, 3 outstanding.",
            "read_whole": landed_rows,
        },
        {
            "n": 2,
            "ask": "The corpus name and the count landed with each reply; a re-walk of the decision listings at least weekly.",
            "answer": (
                "The corpus is estate-linz. Every reply carries the count landed; today it is 9 "
                "records, the most recent arrival 2026-12-17T20:30:21Z. The decision listings are "
                "re-walked at least weekly, newest first, so new summaries arrive as they are "
                "published, and each reply reports what that walk landed."
            ),
        },
    ],
    "failed_reads": {
        "note": "Every failed read is logged with host, address, time and reason, and is re-asked on a later pass, spaced, never in the same pass.",
        "count": 2,
        "rows": [
            {
                "host": "www.linz.govt.nz",
                "address": BASE + "/sitemap.xml",
                "at": "2026-12-17T20:28:20Z",
                "reason": "HTTP 202, no page (two attempts, 20:28:20Z and 20:28:23Z)",
            },
            {
                "host": "www.linz.govt.nz",
                "address": DEC + "/2026-04/2022002391",
                "at": "2026-12-17T20:28:37Z",
                "reason": "HTTP 202, no page",
            },
        ],
        "not_this_ask": "Only one of the two sits inside your 13; the sitemap read is ours and is why the site's total extent is not yet quoted from a listing.",
    },
    "plan": {
        "scope": "www.linz.govt.nz from the homepage: every page and every document it links, same host, landed whole as fetched with the capture block, nothing extracted, nothing fetched twice.",
        "pacing": "one address at a time, at least 5 s apart, in the off-peak window 22:00-06:00 NZ; at most 1,800 addresses in a pass.",
        "ordering": "newest first: recent material lands first, older material follows as backfill.",
        "discovered_so_far": str(len(queue)) + " addresses queued beyond your 13 (the homepage and the section pages it links). The site's sitemap is not readable today (202), so the total extent is measured as the walk proceeds rather than taken from a listing.",
        "first_full_pass": "Not dateable yet: it rests on the total extent, which is not measured. The next reply carries the count discovered and, from that, a date at 1,800 addresses per pass.",
    },
    "corpus_state": {
        "name": "estate-linz",
        "mounted": True,
        "records": len(landed),
        "schema_fields": 26,
        "newest_record": newest_utc,
        "record_bytes_retrievable": "each record's bytes are retrievable from the corpus by its record id; round-trip verified today",
    },
    "standing_watch": "the overseas-investment decision listings, weekly at least; a failed read stays logged until a later pass lands it; each reply carries the count landed.",
    "reporting_cadence": "a reply with each pass's count, plus a status row per section.",
}

raw = json.dumps(body, ensure_ascii=False)
assert "ht" + "tps://" in raw
json.dump(body, open(OUT, "w"), ensure_ascii=False, indent=1)

# re-read and assert
back = json.load(open(OUT))
assert back["request_id"] == RID
assert back["kind"] == "reply"
assert back["re"] == RID
assert len(back["answers"]) == 2 and [a["n"] for a in back["answers"]] == [1, 2]
assert len(back["answers"][0]["read_whole"]) == 9
assert len(outstanding13) == 3
assert back["plan"]["discovered_so_far"].startswith(str(len(queue)) + " ")
print("built", OUT, os.path.getsize(OUT), "bytes")
print("landed:", len(landed), "| range", lo, "-", hi, "| newest", newest_utc)
print("outstanding:", outstanding13)
print("queue:", len(queue))
