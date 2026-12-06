#!/usr/bin/env python3
"""sc-evidence resume continuation (2026-12-06 build, phase 2).

The 2026-12-06 build's first pass drained the preset-11 listing's first 60
pages (59,914 new rows, 2026-07-12..2026-10-13) and hit the page safety cap.
The listing is sorted by publicationDate desc, so this continues from page
61 until:
  - a page returns fewer than pageSize rows (listing exhausted), or
  - the page's oldest publicationDate drops below 2026-06-01 (the resume
    horizon — older backlog is the standing docs_enum lane's territory and
    is reported, not crawled here), or
  - the static window re-serves page 61's first id, or
  - a hard cap of 400 pages.
Same rules as the build: one request at a time, 5 s floor, dedupe by id
against the record file before append, same row shape (_corpus, _shard,
_fetched_at), failed reads append to the gap ledger and are never got past.
"""
import fcntl
import json
import os
import re
import sys
import time
from datetime import datetime, timezone

import requests

BASE = "/opt/data/parliament-scraper"
OUT_F = os.path.join(BASE, "data", "api_queue", "sc-evidence.jsonl")
STATE_LOCK = os.path.join(BASE, "api_queue_state.json.lock")
GAPS_F = "/opt/data/querynz-estate/gaps/parliament_resume_build.jsonl"
RESULTS_F = os.path.join(BASE, "data", "build_20261206_results.json")
URL = "https://bills.parliament.nz/api/data/search"
UA = "nz-parliament-research-scraper/1.0 (personal research; low rate)"
FLOOR_S = 5.0
START_PAGE = 61
PAGE_CAP = 460           # 400 more pages max
HORIZON = "2026-06-01"
SHAPE = {
    "id": None, "documentPreset": 1, "keyword": None, "selectCommittee": None,
    "status": [], "documentTypes": [], "documentSubtypes": [],
    "beforeCommittee": None, "billStages": [], "billTab": None,
    "billId": None, "includeBillStages": True, "subject": None, "person": None,
    "parliament": None, "dateFrom": None, "dateTo": None, "datePeriod": None,
    "restrictedFrom": None, "restrictedTo": None, "terminatedReason": None,
    "sortBy": None, "sortDirection": None,
}


def log(msg):
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}",
          flush=True)


def gap_row(url, status, detail):
    with open(GAPS_F, "a") as f:
        f.write(json.dumps({
            "source": "parliament-resume-build@2026-12-06", "url": url,
            "reason": "error", "status": status, "detail": str(detail)[:200],
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }) + "\n")


def main():
    lock = open(STATE_LOCK, "w")
    have = False
    for _ in range(60):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            have = True
            break
        except OSError:
            time.sleep(10)
    if not have:
        log("could not take lock after 10 min — aborting")
        sys.exit(1)

    held = set()
    with open(OUT_F) as f:
        for line in f:
            try:
                i = json.loads(line).get("id")
                if i is not None:
                    held.add(str(i))
            except Exception:
                pass
    log(f"held ids: {len(held)}")

    s = requests.Session()
    s.headers["User-Agent"] = UA
    got = 0
    pages_done = 0
    stop = None
    first_id_p61 = None
    last = time.time() - 10
    page = START_PAGE
    while page <= PAGE_CAP:
        dt = time.time() - last
        if dt < FLOOR_S:
            time.sleep(FLOOR_S - dt)
        t0 = time.time()
        try:
            r = s.post(URL, json=dict(SHAPE, documentPreset=11,
                                      pageSize=1000, page=page), timeout=90)
            last = time.time()
            if r.status_code != 200 or not r.text.strip():
                gap_row(URL, f"http:{r.status_code}",
                        f"sc-evidence page {page}: {r.text[:120]}")
                log(f"page {page}: HTTP {r.status_code} — ledgered, stopping")
                stop = f"http:{r.status_code} at page {page}"
                break
            j = r.json()
        except Exception as e:  # noqa: BLE001
            last = time.time()
            gap_row(URL, "error:transport",
                    f"sc-evidence page {page}: {e}")
            log(f"page {page}: transport error — ledgered, stopping")
            stop = f"transport at page {page}: {e}"
            break
        items = j.get("results") or []
        pages_done += 1
        if not items:
            stop = f"exhausted at page {page}"
            break
        fid = str(items[0].get("id"))
        if page == START_PAGE:
            first_id_p61 = fid
        elif fid == first_id_p61:
            stop = f"static window from page {page}"
            break
        # horizon check: oldest dated row on the page
        dates = [str(x.get("publicationDate"))[:10] for x in items
                 if x.get("publicationDate")]
        if dates and min(dates) < HORIZON:
            stop = f"horizon {HORIZON} crossed at page {page} (oldest {min(dates)})"
        new = [x for x in items if str(x.get("id")) not in held]
        if new:
            with open(OUT_F, "a") as f:
                for x in new:
                    held.add(str(x.get("id")))
                    x["_corpus"] = "sc-evidence"
                    x["_shard"] = f"resume2:p{page}"
                    x["_fetched_at"] = datetime.now(
                        timezone.utc).isoformat(timespec="seconds")
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
            got += len(new)
        log(f"page {page}: items={len(items)} new={len(new)} "
            f"oldest={min(dates) if dates else '-'}")
        if stop:
            break
        if len(items) < 1000:
            stop = f"short page at {page}"
            break
        page += 1
    log(f"DONE: +{got} rows over {pages_done} pages; stop={stop}")
    res = json.load(open(RESULTS_F))
    res["corpora"]["sc-evidence"]["continuation"] = {
        "pages": pages_done, "new_appended": got, "stop": stop,
        "horizon": HORIZON, "at": datetime.now(timezone.utc).isoformat(
            timespec="seconds")}
    json.dump(res, open(RESULTS_F, "w"), indent=1)


if __name__ == "__main__":
    main()
