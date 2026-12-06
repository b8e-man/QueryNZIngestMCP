#!/usr/bin/env python3
"""Gazette sizing walk via the sanctioned wayback-rescue pattern
(runtime/wayback_rescue.py, gap-ledger 2026-11-05): the live Gazette host is
HELD (HTTP 403 block, 2026-12-06T09:02:43Z, gap-rowed, never got past); the
Archive holds copies of the Gazette's own issue-listing pages. One request
every 5 s, estate UA. CDX census first: what issue-listing shapes exist."""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter

UA = "QueryNZ/1.0 (research aggregator; contact: admin@followthemoney.nz)"
PAUSE_S = 5.0

def cdx(pattern, extra=None, limit="3000"):
    q = {"url": pattern, "output": "json", "collapse": "urlkey",
         "fl": "original,timestamp,statuscode", "limit": limit}
    u = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(u, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        rows = json.load(r)
    time.sleep(PAUSE_S)
    return rows[1:]

rows = cdx("gazette.govt.nz/issues*")
print("issues* rows:", len(rows))
shapes = Counter()
for orig, ts, code in rows:
    shapes[re.sub(r"\d+", "N", orig)] += 1
for s, c in shapes.most_common(30):
    print(c, s)
json.dump(rows, open("/tmp/gaz_issues_cdx.json", "w"))

# also: how does the site name its issue listing pages generally?
rows2 = cdx("gazette.govt.nz/", "filter=original:.*issue.*", limit="500")
print("homepage-ish issue rows:", len(rows2))
for r in rows2[:15]:
    print(r)
