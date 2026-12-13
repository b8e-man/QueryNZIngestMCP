#!/usr/bin/env python3
"""Parliament Wayback enumerator — builds and REFRESHES the document queue.

CDX prefix enumeration over www.parliament.nz/en/* and www3.parliament.nz/en/*
(te reo /mi/ mirrors deliberately EXCLUDED), year-sliced to dodge the 50K
row cap (collapse=urlkey dedupes the union). Skip-types (calendar/ical,
alerts/maintenance, ajax/) excluded.

Since 2026-12-11 the queue's ingest identity is (address, capture ts) — a
queue row carries `latest_ts`, the newest capture the archive held when the
row was written. This walk therefore also REFRESHES: a queued address whose
CDX newest capture is newer than its row's `latest_ts` gets that row
updated, so the batch's re-walk can land the new capture as an updated
reading (under the old per-ADDRESS dedupe a newly captured snapshot of a
held page could never land — the corpus froze 2026-11-26). Brand-new
addresses are appended as before.

Writes/refreshes /opt/data/parliament-scraper/wayback_queue.jsonl
  {"url", "latest_ts", "source"}   (rewritten atomically when changed)

Cycles forever: 16 (prefix, slice) pairs per cycle, ~6 slices per daily run
(budget/resume: state tracks completed slices; when a cycle completes the
next daily run starts a fresh one — scan and refresh are the same walk now).
Idempotent — safe to run daily (cron). Silent on success.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
QUEUE_F = os.path.join(BASE, "wayback_queue.jsonl")
CDX = "https://web.archive.org/cdx/search/cdx"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"}

SKIP_TYPES = ("calendar/ical", "alerts/maintenance", "ajax/")
SLICES = [(1996, 1999), (2000, 2012), (2013, 2016), (2017, 2019),
          (2020, 2021), (2022, 2023), (2024, 2025), (2026, 2026)]
PREFIXES = ("www.parliament.nz/en/", "www3.parliament.nz/en/")
STATE_F = os.path.join(BASE, "data", "wayback_enum_state.json")
SLICES_PER_RUN = 6


def key_of(url):
    return (url.split("://", 1)[-1].split("?")[0].split("#")[0]
            .rstrip("/").lower())


def cdx_slice(prefix, y0, y1):
    q = urllib.parse.urlencode({
        "url": prefix + "*", "output": "json", "fl": "original,timestamp",
        "collapse": "urlkey", "filter": "statuscode:200",
        "from": str(y0), "to": str(y1), "limit": "50000"})
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(CDX + "?" + q, headers=UA),
                                        timeout=30) as r:
                data = json.loads(r.read())
            return [(row[0], row[1]) for row in data[1:]]
        except Exception:
            time.sleep(5)
    return None


def load_state():
    state = {"done": [], "cycle": 1}
    if os.path.exists(STATE_F):
        try:
            state = json.load(open(STATE_F))
        except Exception:
            pass
    # state["done"] holds flat strings ("prefix|y0-y1"); older writers saved
    # char-tuples via tuple(x) on strings. Normalise everything to str so the
    # membership test and sorted() both work (tuple/str mix crashed sorted()).
    done_slices = set()
    for x in state.get("done", []):
        if isinstance(x, (list, tuple)):
            done_slices.add("|".join(str(i) for i in x))
        else:
            done_slices.add(str(x))
    return state, done_slices


def main():
    state, done_slices = load_state()

    found = {}
    walked = 0
    for prefix in PREFIXES:
        for y0, y1 in SLICES:
            key = f"{prefix}|{y0}-{y1}"
            if key in done_slices:
                continue
            rows = cdx_slice(prefix, y0, y1)
            if rows is None:
                print(f"CDX failed: {prefix} {y0}-{y1}", file=sys.stderr)
                sys.exit(1)
            for url, ts in rows:
                path = url.split("://", 1)[-1].split("/", 1)[-1].lower()
                if any(s in path for s in SKIP_TYPES):
                    continue
                key2 = key_of(url)
                if ts > found.get(key2, ("", ""))[1]:
                    found[key2] = (url, ts)
            done_slices.add(key)
            state["done"] = sorted(done_slices)
            with open(STATE_F, "w") as f:
                json.dump(state, f)
            walked += 1
            time.sleep(1.5)
            if walked >= SLICES_PER_RUN:
                break
        if walked >= SLICES_PER_RUN:
            break

    # current queue by canonical key: key2 -> row index
    rows = []
    if os.path.exists(QUEUE_F):
        with open(QUEUE_F) as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    by_key = {}
    for i, r in enumerate(rows):
        k = key_of(r.get("url", ""))
        if k and (k not in by_key or r.get("latest_ts", "") > rows[by_key[k]].get("latest_ts", "")):
            by_key[k] = i

    updated = added = 0
    for key2, (url, ts) in found.items():
        i = by_key.get(key2)
        if i is None:
            rows.append({"url": url, "latest_ts": ts, "source": "cdx"})
            by_key[key2] = len(rows) - 1
            added += 1
        elif ts > rows[i].get("latest_ts", ""):
            rows[i]["latest_ts"] = ts
            updated += 1

    if updated or added:
        tmp = QUEUE_F + ".tmp"
        with open(tmp, "w") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.replace(tmp, QUEUE_F)

    if len(done_slices) >= len(PREFIXES) * len(SLICES):
        # cycle complete: the next daily run starts a fresh one
        state["done"] = []
        state["cycle"] = state.get("cycle", 1) + 1
        with open(STATE_F, "w") as f:
            json.dump(state, f)

    print(f"enum: {len(found)} urls found, {added} new queued, "
          f"{updated} latest_ts refreshed, cycle {state.get('cycle', 1)} "
          f"({len(done_slices)}/{len(PREFIXES) * len(SLICES)} slices)",
          file=sys.stderr if added == 0 and updated == 0 else sys.stdout)
    sys.exit(0)


if __name__ == "__main__":
    main()
