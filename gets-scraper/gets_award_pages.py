#!/usr/bin/env python3
"""gets_award_pages.py — the award-pages backfill lane
(estate-gets-award-pages@2026-12-08).

For every RFX ID in the MBIE award-notice CSVs (data/external/), fetch the
tender's own page https://www.gets.govt.nz/ExternalTenderDetails.htm?id=<id>
landed whole as fetched into the gets corpus with the standard capture block.

Consumer pace rules for this lane:
  one connection; generous gap between requests (GAP seconds, well above
  the usual 1s floor); nothing fetched twice (shared done.jsonl dedupe);
  open pages only, no login; a challenge/CAPTCHA is a logged failed read,
  never solved; a request from MBIE to stop is honoured; a page GETS no
  longer serves (404/410) is a logged failed read, not retried.

Window-bounded: exits before UTC_END so it only ever runs inside the
off-peak NZ night (22:00-06:00 NZ = 09:00-17:00 UTC during NZDT).
"""
import argparse
import csv
import fcntl
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone

BASE = "/opt/data/gets-scraper"
sys.path.insert(0, BASE)
import gets_capture as gc  # UA, fetch, store_bytes, parse_fields, TITLE_RE

DONE_F = os.path.join(BASE, "done.jsonl")
RECORDS_F = os.path.join(BASE, "records.jsonl")
LOCK_F = os.path.join(BASE, "state", "award_pages.lock")
LOG_F = os.path.join(BASE, "logs", "award_pages.log")

AWARD_CSVS = [
    os.path.join(BASE, "data", "external", "gets-award-notices.csv"),
    os.path.join(BASE, "data", "external", "gets-award-notices-historic.csv"),
]

GAP = 20.0                 # seconds between requests (well above usual floor)
UTC_START = 9 * 3600       # 09:00 UTC = 22:00 NZDT
UTC_END = 16 * 3600 + 55 * 60   # 16:55 UTC hard stop (06:00 NZ is 17:00)

CHALLENGE_MARKERS = ("incapsula", "captcha", "cf-chl", "just a moment")


def utc_secs():
    n = datetime.now(timezone.utc)
    return n.hour * 3600 + n.minute * 60 + n.second


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def award_ids():
    """RFX IDs in CSV order (dedup, nothing fetched twice downstream)."""
    seen, out = set(), []
    for f in AWARD_CSVS:
        if not os.path.exists(f):
            continue
        with open(f, newline="", encoding="cp1252", errors="replace") as fh:
            r = csv.DictReader(fh)
            col = next((c for c in (r.fieldnames or [])
                        if c.strip().lstrip("﻿").lower() in ("rfx id", "rfx_id")),
                       None)
            if not col:
                continue
            for row in r:
                v = (row.get(col) or "").strip()
                if re.fullmatch(r"\d{6,9}", v) and v not in seen:
                    seen.add(v)
                    out.append(v)
    return out


def load_done():
    done = {}
    if os.path.exists(DONE_F):
        with open(DONE_F) as f:
            for line in f:
                try:
                    r = json.loads(line)
                    done[r["url"]] = r
                except Exception:
                    pass
    return done


def terminal(rec):
    if not rec:
        return False
    if rec.get("status") in ("ok", "http_404", "http_410", "challenge"):
        return True
    return rec.get("attempts", 0) >= 3


def record_done(done, url, status, **extra):
    r = done.get(url, {"url": url, "attempts": 0})
    r["attempts"] = r.get("attempts", 0) + 1
    r.update(status=status, last_try=now_iso(), **extra)
    done[url] = r
    with open(DONE_F, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")


def record_doc(url, body, ctype, rel, rfx, title):
    sha = hashlib.sha256(body).hexdigest()
    out = {
        "url": url, "kind": "tender_notice", "fetched_at": now_iso(),
        "http_status": 200, "sha256": sha, "path": rel,
        "bytes": len(body), "content_type": ctype,
        "http_headers": dict(gc.LAST_HEADERS),
        "case_slug": rfx, "court": "gets", "case_name": title[:300],
        "discovered_via": "mbie-award-csv-backfill",
        "page_fields": gc.parse_fields(body.decode("utf-8", errors="replace")),
    }
    pf = out["page_fields"]
    for src_k, dst_k in (("Supplier", "award_supplier"),
                         ("Awarded To", "award_supplier"),
                         ("Award Date", "award_date"),
                         ("Open Date", "open_date"),
                         ("Tender Coverage", "coverage"),
                         ("Categories", "categories"),
                         ("Regions", "regions")):
        if src_k in pf and not out.get(dst_k):
            out[dst_k] = pf[src_k]
    with open(RECORDS_F, "a") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gap", type=float, default=GAP)
    ap.add_argument("--budget", type=int, default=580,
                    help="max seconds of wall time per invocation")
    args = ap.parse_args()

    t0 = time.time()
    now = utc_secs()
    if not (UTC_START <= now < UTC_END):
        sys.exit(0)                     # off-peak NZ nights only
    deadline = min(t0 + args.budget, t0 + max(0.0, (UTC_END - now) - 5))

    os.makedirs(os.path.dirname(LOCK_F), exist_ok=True)
    lock = open(LOCK_F, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(0)                     # a tick is already draining

    done = load_done()
    os.makedirs(os.path.join(BASE, "data", "pages"), exist_ok=True)

    ok = failed = challenges = 0
    for rfx in award_ids():
        url = f"https://www.gets.govt.nz/ExternalTenderDetails.htm?id={rfx}"
        if terminal(done.get(url)):
            continue
        if time.time() > deadline:
            break
        time.sleep(args.gap)
        status, body, ctype = gc.fetch(url)
        if status in (404, 410):
            record_done(done, url, f"http_{status}")   # logged, not retried
            failed += 1
            continue
        if status != 200:
            record_done(done, url, f"http_{status}")
            failed += 1
            continue
        low = body[:4000].decode("utf-8", errors="replace").lower()
        if any(m in low for m in CHALLENGE_MARKERS):
            record_done(done, url, "challenge")        # failed read, never solved
            challenges += 1
            continue
        rel = gc.store_bytes(os.path.join("pages", f"gets-{rfx}.html"), body)
        m = gc.TITLE_RE.search(body.decode("utf-8", errors="replace"))
        title = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
        title = re.sub(r"^GETS\s*\|\s*", "", title)
        record_doc(url, body, ctype, rel, rfx, title)
        record_done(done, url, "ok", sha256=hashlib.sha256(body).hexdigest())
        ok += 1

    os.makedirs(os.path.dirname(LOG_F), exist_ok=True)
    with open(LOG_F, "a") as f:
        f.write(f"{now_iso()} award-pages ok={ok} failed={failed} "
                f"challenge={challenges} secs={time.time()-t0:.0f}\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
