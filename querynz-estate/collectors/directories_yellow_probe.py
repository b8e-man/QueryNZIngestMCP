#!/usr/bin/env python3
"""Yellow live probe: one polite attempt at the yellow.co.nz sitemap route
(robots.txt, then the sitemap it names). A challenge is a failed read
(ledger row), never got past, never retried hard. yellowpages.co.nz is
defunct (measured 2026-11-13) — no live fetch is attempted there; its
history is the CDX walk's job. Built once; the weekly tick may re-run it.
"""
import re
import sys

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

CORPUS = "yellow"
PURPOSE = "yellow-live-probe"
LOC_RE = re.compile(rb"<loc>\s*([^<\s]+)\s*</loc>", re.I)


def try_fetch(url, kind):
    r = dl.http_get(url, PURPOSE, CORPUS)
    ch = dl.looks_challenged(r)
    if ch:
        dl.ledger("yellow.co.nz", r.get("final_url") or url, ch, r["status"], note="yellow-live-probe")
        print("CHALLENGED %s -> ledger row" % url)
        return None
    if not r["ok"] or r["status"] != 200:
        dl.ledger("yellow.co.nz", url, "http-%s" % r["status"], r["status"], note="yellow-live-probe")
        print("HTTP %s %s -> ledger row" % (r["status"], url))
        return None
    row = dl.land(CORPUS, kind, url, r, {"route": "yellow-live-probe"})
    print("landed %s: %s (%d bytes)%s" % (kind, row.get("sha256"), row.get("size", 0),
                                          " [dedup]" if row.get("dedup") else ""))
    return r


def main():
    robots = try_fetch("https://www.yellow.co.nz/robots.txt", "robots-txt")
    if not robots:
        # robots.txt challenged (Cloudflare "Attention Required" = a JS
        # challenge a plain fetch cannot solve) or unroutable: the live sitemap
        # refresh is deferred. yellow's data is collected by the CDX walk
        # (Wayback/Common Crawl), so this is a soft miss — not a stage failure
        # that should abort the tick. The challenged reason is already ledgered.
        print("yellow live-probe deferred (robots.txt not fetchable); CDX covers the corpus")
        return 0
    body = robots["body"]
    smurls = re.findall(r"(?im)^\s*sitemap\s*:\s*(\S+)", body.decode("utf-8", "replace"))
    if not smurls:
        print("robots.txt names no sitemap; trying conventional paths")
        smurls = ["https://www.yellow.co.nz/sitemap.xml"]
    n = 0
    for i, smu in enumerate(smurls):
        if i >= 3:  # polite handful, not a crawl
            break
        r = try_fetch(smu, "sitemap")
        if r:
            n += 1
            subs = [m.decode("utf-8", "replace") for m in LOC_RE.findall(r["body"])]
            if subs:
                print("sitemap lists %d urls; sub-sitemap walk deferred to the nightly budget" % len(subs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
