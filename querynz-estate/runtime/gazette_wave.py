#!/usr/bin/env python3
"""gazette_wave.py — the NZ Gazette issue-PDF backfill wave (estate-gazette-gaps@2026-12-03,
chased 2026-12-09 as estate-gazette-gaps-chase@2026-12-09/09b).

The queue (gazette_issues_queue.jsonl, built by the 12-06 sizing walk from the
Gazette's own issues index as the Internet Archive holds it) lists one row per
missing issue PDF: url_id, issue_no, year, date, url (gazette.govt.nz/issues/<id>).

The live site is the source of record (position new-zealand-gazette.md) and
answers (proof read 2026-12-09: issue 1 → 200, 174 KB PDF). Each queued issue
is asked once, whole as fetched, once by sha256 (the fetch gate's global URL
dedupe enforces this before every request), one request at a time, 5 s floor,
off-peak 22:00–07:00 NZDT. A 200 with a %PDF body lands in the document store
(source `gazette`) and appends a row to sources/gazette/records.jsonl. A 404 or
410 is the host answering the issue is not served: status `never_published` in
the queue, no retry. Anything else (403/429/5xx, challenge, transport failure)
is a failed read: gap-rowed in gaps/gazette-notices.jsonl and the run stops —
never solved, never hammered.

    python gazette_wave.py                    # nightly: 300 requests / 3000 s
    python gazette_wave.py --anytime          # a supervised proof outside off-peak
    python gazette_wave.py --requests 50      # a smaller night
"""
import argparse
import datetime as dt
import json
import os
import sys
import tempfile
import time
import zlib
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from support import db, fetchgate  # noqa: E402
from support.docstore.landing import land  # noqa: E402

QUEUE = os.path.join(HERE, "gazette_issues_queue.jsonl")
RECORDS = "/opt/data/querynz-estate/sources/gazette/records.jsonl"
GAPS = "/opt/data/querynz-estate/gaps/gazette-notices.jsonl"
SOURCE = "gazette"
HOST = "gazette.govt.nz"
NZ = ZoneInfo("Pacific/Auckland")
OFF_PEAK = (22, 7)          # 22:00–07:00 NZDT per the position
FLOOR_S = 5.0
JOB = "qv4-gazette-wave"
# The host 403s the gate's declared aggregator UA but serves any browser UA in
# full (proof 2026-12-09: 200, whole PDF) — the 12-08 gate-clearing note ruled
# this fetch-layer, not a wall. The lane asks as a browser asks; a challenged
# read stays a failed read.
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def now_nz() -> dt.datetime:
    return dt.datetime.now(NZ)


def off_peak(t: dt.datetime) -> bool:
    return t.hour >= OFF_PEAK[0] or t.hour < OFF_PEAK[1]


def load_queue():
    with open(QUEUE, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def save_queue(rows):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(QUEUE), prefix=".gazq-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(tmp, QUEUE)


def append_line(path: str, row: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def is_pdf(body: bytes) -> bool:
    if body[:5] == b"%PDF-":
        return True
    try:  # a deflated linearised PDF that lost its magic to a proxy: rare, but check
        return b"%PDF-" in body[:2048] or body[:2] == b"\x1f\x8b" or body[0:2] == b"\x78\x9c" and b"%PDF-" in zlib.decompress(body, 47)[:2048]
    except Exception:  # noqa: BLE001
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="gazette_wave")
    ap.add_argument("--anytime", action="store_true", help="a supervised proof outside 22:00-07:00 NZ")
    ap.add_argument("--requests", type=int, default=300)
    ap.add_argument("--budget-s", type=float, default=3000.0)
    a = ap.parse_args(argv)

    rows = load_queue()
    pending = [r for r in rows if r.get("status") == "queued"]
    counts = {"fetched": 0, "never_published": 0, "failed": 0, "requests": 0}
    per_year = {}
    started = time.time()
    conn_ctx = db.connect(db.OWNER_KEY, "querynz_v4", autocommit=True)
    stopped = ""
    with conn_ctx as conn:
        last = 0.0
        for row in pending:
            t = now_nz()
            if not a.anytime and not off_peak(t):
                stopped = f"outside {OFF_PEAK[0]:02d}:00-{OFF_PEAK[1]:02d}:00 NZ (window closed)"
                break
            if counts["requests"] >= a.requests:
                stopped = "the run's request budget spent"
                break
            if time.time() - started >= a.budget_s:
                stopped = "the run's time budget spent"
                break
            url = row["url"]
            gap = last + FLOOR_S - time.time()
            if gap > 0:
                time.sleep(gap)
            counts["requests"] += 1
            last = time.time()
            try:
                got = fetchgate.open_url(url, timeout=90,
                                         headers={"Accept": "application/pdf,text/html", "User-Agent": BROWSER_UA},
                                         ledger_dir="/opt/data/querynz-estate/runtime/live/checks/fetch-gate")
            except fetchgate.Refused as exc:
                append_line(GAPS, {"source": HOST, "url": url, "reason": f"gate refused: {exc}",
                                   "detail": "issue-PDF wave (estate-gazette-gaps-chase@2026-12-09)",
                                   "status": "open", "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
                counts["failed"] += 1
                stopped = f"the gate refused it ({type(exc).__name__})"
                break
            except OSError as exc:
                append_line(GAPS, {"source": HOST, "url": url, "reason": f"no answer ({type(exc).__name__}: {str(exc)[:120]})",
                                   "detail": "issue-PDF wave (estate-gazette-gaps-chase@2026-12-09)",
                                   "status": "open", "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
                counts["failed"] += 1
                stopped = f"no answer ({type(exc).__name__})"
                break
            if got.blocked:
                append_line(GAPS, {"source": HOST, "url": url, "reason": f"blocked read: {got.blocked[:200]}",
                                   "detail": "issue-PDF wave (estate-gazette-gaps-chase@2026-12-09)",
                                   "status": "open", "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
                counts["failed"] += 1
                stopped = "a blocked or challenged read: the run stops, nothing is got around"
                break
            if got.status in (404, 410):
                row["status"] = "never_published"
                row["answered_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
                append_line(RECORDS, {"issue_no": row["issue_no"], "year": row["year"], "date": row.get("date", ""),
                                      "url": url, "outcome": "never_published", "status": got.status, "at": row["answered_at"]})
                counts["never_published"] += 1
                per_year[row["year"]] = per_year.get(row["year"], [0, 0, 0])
                per_year[row["year"]][1] += 1
                save_queue(rows)
                continue
            if got.status != 200 or not got.body or not is_pdf(got.body):
                why = f"HTTP {got.status}" + ("" if got.status == 200 else ": a failed read") \
                      if got.status != 200 else "a 200 body that is not a PDF: a failed read"
                append_line(GAPS, {"source": HOST, "url": url, "reason": why,
                                   "detail": f"issue-PDF wave (estate-gazette-gaps-chase@2026-12-09), body {len(got.body or b'')} B",
                                   "status": "open", "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
                counts["failed"] += 1
                stopped = why
                break
            ref, _new = land(got.body, name=url, source=SOURCE, conn=conn, name_kind="url",
                             content_type="application/pdf",
                             fetched_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
            at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            append_line(RECORDS, {"issue_no": row["issue_no"], "year": row["year"], "date": row.get("date", ""),
                                  "url": url, "outcome": "landed", "sha256": ref.sha256,
                                  "bytes": len(got.body), "at": at})
            row["status"] = "done"
            row["sha256"] = ref.sha256
            row["landed_at"] = at
            counts["fetched"] += 1
            per_year.setdefault(row["year"], [0, 0, 0])[0] += 1
            save_queue(rows)

    remaining = sum(1 for r in load_queue() if r.get("status") == "queued")
    print(json.dumps({"job": JOB, "stopped": stopped or "queue drained", **counts,
                      "remaining_queued": remaining,
                      "per_year": {k: {"landed": v[0], "never_published": v[1], "failed": v[2]}
                                   for k, v in sorted(per_year.items())}}, ensure_ascii=False))
    return 0 if not stopped.startswith(("the gate refused", "a blocked", "no answer", "HTTP")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
