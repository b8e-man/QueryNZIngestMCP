#!/usr/bin/env python3
"""Whitepages sitemap walk: the sitemap index + every sub-sitemap, whole as
fetched, as documents. Committed as 31 reads (index + 30 sub-sitemaps); the
actual count is whatever the index lists. Idempotent: sub-sitemaps already
landed (by digest) are skipped without re-fetching ONLY if the index row for
them is unchanged... simplest honest rule: we re-walk the index each run (it
is the current-copy record), and re-fetch a sub-sitemap only if we have not
landed its bytes from this same index URL before (url-keyed skip in state).
The weekly current-copy tick re-reads the index and any changed sub-sitemap
(digest dedupe catches unchanged bytes for free).
"""
import re
import sys

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

CORPUS = "whitepages"
PURPOSE = "sitemap-walk"

LOC_RE = re.compile(rb"<loc>\s*([^<\s]+)\s*</loc>", re.I)


def main():
    index_url = dl.CORPORA and "https://www.whitepages.co.nz/sitemap.xml"
    # robots.txt first: one read, documents the permission on the record
    robots = dl.http_get("https://www.whitepages.co.nz/robots.txt", PURPOSE, CORPUS)
    if robots["ok"] and robots["status"] == 200:
        dl.land(CORPUS, "robots-txt", robots["final_url"], robots, {"route": "sitemap-walk"})
    elif dl.looks_challenged(robots):
        dl.ledger("whitepages.co.nz", robots["final_url"], dl.looks_challenged(robots), robots["status"])
    else:
        dl.ledger("whitepages.co.nz", index_url, "robots-http-%s" % robots["status"], robots["status"])

    idx = dl.http_get(index_url, PURPOSE, CORPUS)
    ch = dl.looks_challenged(idx)
    if ch:
        dl.ledger("whitepages.co.nz", index_url, ch, idx["status"])
        print(json_dumps({"index": "challenged"}))
        return 1
    if not idx["ok"] or idx["status"] != 200:
        dl.ledger("whitepages.co.nz", index_url, "http-%s" % idx["status"], idx["status"])
        return 1
    idx_row = dl.land(CORPUS, "sitemap-index", index_url, idx, {"route": "sitemap-walk"})
    if idx_row.get("dedup"):
        print("index bytes unchanged (dedup): %s" % idx_row["sha256"])
        # still parse the landed copy for the sub-sitemap list
        body = dl.read_doc(CORPUS, idx_row["file"])
    else:
        body = idx["body"]
        print("index landed: %s (%d bytes)" % (idx_row["sha256"], idx_row["size"]))

    subs = [m.decode("utf-8", "replace") for m in LOC_RE.findall(body)]
    # only sitemap entries (the index should list only .xml)
    subs = [u for u in subs if ".xml" in u]
    print("index lists %d sub-sitemaps" % len(subs))

    walked = dl.load_state(CORPUS, "sitemap_walked.json", {})  # sub-url -> sha
    n_new = n_dedup = n_fail = 0
    for i, u in enumerate(subs):
        prev = walked.get(u)
        if prev:
            n_dedup += 1
            continue
        r = dl.http_get(u, PURPOSE, CORPUS)
        ch = dl.looks_challenged(r)
        if ch:
            dl.ledger("whitepages.co.nz", u, ch, r["status"], note="sub-sitemap")
            n_fail += 1
            continue
        if not r["ok"] or r["status"] != 200:
            dl.ledger("whitepages.co.nz", u, "http-%s" % r["status"], r["status"], note="sub-sitemap")
            n_fail += 1
            continue
        row = dl.land(CORPUS, "sitemap", u, r, {"route": "sitemap-walk", "position": i})
        if row.get("dedup"):
            n_dedup += 1
            walked[u] = row["sha256"]
        else:
            n_new += 1
            walked[u] = row["sha256"]
            print("sub-sitemap %d/%d landed: %s (%d bytes)" % (i + 1, len(subs), row["sha256"], row["size"]))
    dl.save_state(CORPUS, "sitemap_walked.json", walked)
    print("walk done: %d subs, %d new, %d dedup, %d failed" % (len(subs), n_new, n_dedup, n_fail))
    return 0


def json_dumps(o):
    import json
    return json.dumps(o)


if __name__ == "__main__":
    sys.exit(main())
