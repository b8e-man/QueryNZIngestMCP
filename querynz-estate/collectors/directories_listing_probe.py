#!/usr/bin/env python3
"""Listing-page probes: the nightly budget of listing URLs from the landed
whitepages sub-sitemaps. Every page that answers unchallenged lands whole as
fetched. A challenged probe is a FAILED READ (gap-ledger row: source, url,
reason, status, at) and is never got past, never retried hard. Budget:
<=200 probes/night (state: probe_cursor.json). One request at a time, 5 s
floor; nothing fetched twice (digest dedupe).
"""
import re
import sys

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

CORPUS = "whitepages"
PURPOSE = "listing-probe"
DEFAULT_BUDGET = 200
LOC_RE = re.compile(rb"<loc>\s*([^<\s]+)\s*</loc>", re.I)


def listing_urls():
    """All <loc> urls from the landed whitepages sub-sitemap documents,
    in manifest order (stable)."""
    urls = []
    for row in dl.read_manifest(CORPUS):
        if row.get("kind") != "sitemap":
            continue
        body = dl.read_doc(CORPUS, row["file"])
        for m in LOC_RE.findall(body):
            u = m.decode("utf-8", "replace")
            if "whitepages.co.nz" in u:
                urls.append(u)
    return urls


def main():
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_BUDGET
    urls = listing_urls()
    if not urls:
        print("no sub-sitemaps landed yet; run directories_sitemap_walk.py first")
        return 1
    print("sub-sitemap listing universe: %d urls" % len(urls))

    cur = dl.load_state(CORPUS, "probe_cursor.json", {"index": 0, "probe_list_len": 0})
    # if the sitemap universe changed, start from the top for new urls; the
    # dedupe + weekly cycle logic stays url-honest either way
    i = cur.get("index", 0)
    if i >= len(urls):
        print("cursor at end of current sitemap universe (%d); nothing to probe" % len(urls))
        return 0

    done = landed = challenged = failed = dedup = 0
    while i < len(urls) and done < budget:
        u = urls[i]
        i += 1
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
            dedup += 1
        else:
            landed += 1
            print("listing landed: %s (%d bytes)" % (row["sha256"], row["size"]))
    dl.save_state(CORPUS, "probe_cursor.json", {"index": i, "probe_list_len": len(urls)})
    print("probes: %d done, %d landed, %d dedup, %d challenged, %d failed; cursor %d/%d"
          % (done, landed, dedup, challenged, failed, i, len(urls)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
