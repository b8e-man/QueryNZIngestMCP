#!/usr/bin/env python3
"""Listing-page probes: the nightly budget of listing URLs from the landed
whitepages sub-sitemaps. Every page that answers unchallenged lands whole as
fetched. A challenged probe is a FAILED READ (gap-ledger row: source, url,
reason, status, at) and is never got past, never retried hard. Budget:
<=200 probes/night (state: probed_urls.json). One request at a time, 5 s
floor; nothing fetched twice (digest dedupe AND the probed-url set).

Order: NEWEST-FIRST (Arthur's preference, 2026-12-07) — sitemap <lastmod>
descending, ties broken by URL so the order is stable across runs. A URL is
recorded in probed_urls.json as soon as it is asked, so a reorder never
re-hits an address ("a listed URL is never re-hammered").
"""
import re
import sys
from datetime import datetime

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

CORPUS = "whitepages"
PURPOSE = "listing-probe"
DEFAULT_BUDGET = 200
URL_BLOCK_RE = re.compile(rb"<url>(.*?)</url>", re.I | re.S)
LOC_RE = re.compile(rb"<loc>\s*([^<\s]+)\s*</loc>", re.I)
LASTMOD_RE = re.compile(rb"<lastmod>\s*([^<\s]+)\s*</lastmod>", re.I)


def parse_ts(s):
    try:
        return datetime.fromisoformat(s).timestamp()
    except Exception:
        return 0.0


def listing_urls():
    """All (lastmod_sort_key, url) from the landed whitepages sub-sitemaps,
    newest first, stable tie-break by url. Rows without lastmod sort oldest."""
    out = []
    for row in dl.read_manifest(CORPUS):
        if row.get("kind") != "sitemap":
            continue
        body = dl.read_doc(CORPUS, row["file"])
        for block in URL_BLOCK_RE.findall(body):
            m = LOC_RE.search(block)
            if not m:
                continue
            u = m.group(1).decode("utf-8", "replace")
            if "whitepages.co.nz" not in u:
                continue
            lm = LASTMOD_RE.search(block)
            key = parse_ts(lm.group(1).decode("utf-8", "replace")) if lm else 0.0
            out.append((key, u))
    out.sort(key=lambda t: (-t[0], t[1]))
    return [u for _, u in out]


def main():
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_BUDGET
    urls = listing_urls()
    if not urls:
        print("no sub-sitemaps landed yet; run directories_sitemap_walk.py first")
        return 1
    print("sub-sitemap listing universe: %d urls (newest lastmod first)" % len(urls))

    st = dl.load_state(CORPUS, "probed_urls.json", {"probed": [], "count": 0})
    probed = set(st.get("probed", []))
    done = landed = challenged = failed = skipped = 0
    for u in urls:
        if done >= budget:
            break
        if u in probed:
            skipped += 1
            continue
        # mark asked BEFORE the request: a crash mid-fetch still counts the
        # ask, so the address is never re-hammered
        probed.add(u)
        st["probed"] = sorted(probed)
        st["count"] = len(probed)
        if done % 20 == 0:
            dl.save_state(CORPUS, "probed_urls.json", st)
        done += 1
        r = dl.http_get(u, PURPOSE, CORPUS)
        ch = dl.looks_challenged(r)
        if ch:
            dl.ledger("whitepages.co.nz", r.get("final_url") or u, ch, r["status"], note="listing-probe")
            challenged += 1
            continue
        if not r["ok"] or r["status"] != 200:
            dl.ledger("whitepages.co.nz", u, "http-%s" % r["status"], r["status"], note="listing-probe")
            failed += 1
            continue
        row = dl.land(CORPUS, "listing", u, r, {"route": "listing-probe"})
        if row.get("dedup"):
            pass
        else:
            landed += 1
            print("listing landed: %s (%d bytes)" % (row["sha256"], row["size"]))
    dl.save_state(CORPUS, "probed_urls.json", st)
    print("probes: %d done, %d landed, %d challenged, %d failed, %d skipped-done; total probed %d/%d"
          % (done, landed, challenged, failed, skipped, len(probed), len(urls)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
