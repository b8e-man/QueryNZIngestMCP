#!/usr/bin/env python3
"""Hansard / pb-listings refresher — enumerates /en/pb/ from the Wayback CDX.

Since 2026-12-09 www3.parliament.nz/sitemap.xml returns an EMPTY urlset (the
site retired its sitemap), it can no longer enumerate the /en/pb/ space. This
lane now enumerates the same URLs from the Wayback CDX index — one query per
host prefix, collapse by urlkey (statuscode 200), newest capture first — and
appends any URL the corpus has not seen to pb_index.jsonl.

Row shape is unchanged from the sitemap era (so the corpus id_field=url and
date_field=lastmod hold): {"url", "lastmod", "enumerated_at"}, where
"lastmod" now carries a Wayback capture timestamp (ISO) — the URL's earliest
capture, a page-age proxy — because the live sitemap's own lastmod is gone.
Arrival order = most-recently-first-captured first (= newest pages first).

No page content is fetched here (that is scrape_pb.py's budgeted chromium
lane). Silent when nothing new (no_agent watchdog cron). Budget < 120 s.
"""
import argparse
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE = "/opt/data/parliament-scraper"
INDEX = os.path.join(BASE, "data", "pb_index.jsonl")
CDX = "https://web.archive.org/cdx/search/cdx"
UA = "nz-parliament-research-scraper/1.0 (personal research; low rate)"
PREFIXES = ("www3.parliament.nz/en/pb/", "www.parliament.nz/en/pb/")


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_from_cdx(ts):
    """'20201223165132' -> '2020-12-23T16:51:32+00:00' (the sitemap-era format)."""
    if not ts or len(ts) < 14:
        return ""
    return (f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]}"
            f"T{ts[8:10]}:{ts[10:12]}:{ts[12:14]}+00:00")


def existing_urls(path=INDEX):
    urls = set()
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("url"):
                    urls.add(r["url"])
    return urls


def cdx_enum(prefix):
    """One CDX query for a host prefix: the full /en/pb/ URL set (one row per
    url, collapse=urlkey). Returns every URL Wayback has captured — current
    and retired — with its earliest capture timestamp."""
    q = urllib.parse.urlencode({
        "url": prefix + "*",
        "output": "json",
        "fl": "original,timestamp",
        "collapse": "urlkey",
        "filter": "statuscode:200",
        "limit": "50000",
    })
    for attempt in range(3):
        try:
            req = urllib.request.Request(CDX + "?" + q, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            # data[0] is the header row; the rest are [original, timestamp]
            return [(row[0], row[1]) for row in data[1:]]
        except Exception:
            time.sleep(3 * (attempt + 1))
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--time-budget", type=float, default=90)
    ap.add_argument("--index", default=INDEX,
                    help="record file (default: pb_index.jsonl)")
    args = ap.parse_args()
    t0 = time.time()

    index_path = args.index
    os.makedirs(os.path.dirname(os.path.abspath(index_path)), exist_ok=True)

    seen = existing_urls(index_path)
    found = {}  # url -> newest capture ts, for urls the corpus has not seen
    for prefix in PREFIXES:
        if time.time() - t0 > args.time_budget:
            break
        rows = cdx_enum(prefix)
        if rows is None:
            print(f"hansard-index: CDX failed for {prefix}")
            return 1
        for url, ts in rows:
            if url in seen:
                continue
            if url not in found or ts > found[url]:
                found[url] = ts

    # newest capture first overall (freshness-first arrival order)
    ordered = sorted(found.items(), key=lambda kv: kv[1], reverse=True)
    added = 0
    with open(index_path, "a") as f:
        for url, ts in ordered:
            if time.time() - t0 > args.time_budget:
                break
            f.write(json.dumps({"url": url, "lastmod": iso_from_cdx(ts),
                                "enumerated_at": now_iso()},
                               ensure_ascii=False) + "\n")
            added += 1

    if added:
        print(f"hansard-index: +{added} rows from CDX ({len(ordered)} new /en/pb/ urls)")
    # silent when nothing new
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
