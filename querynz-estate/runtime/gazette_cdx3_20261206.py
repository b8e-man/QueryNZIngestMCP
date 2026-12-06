#!/usr/bin/env python3
"""CDX census pass 3: how does gazette.govt.nz name its search/listing/API
surfaces? (The 2018+ missing numbers need an n -> <year>-<code><n> resolution
that the archived pages can name.) Wayback-rescue pattern, 5 s pace."""
import json
import re
import time
import urllib.parse
import urllib.request
from collections import Counter

UA = "QueryNZ/1.0 (research aggregator; contact: admin@followthemoney.nz)"
PAUSE_S = 5.0

def cdx(pattern, extra=None, limit="3000", collapse="urlkey"):
    q = {"url": pattern, "output": "json", "fl": "original,timestamp,statuscode",
         "limit": limit}
    if collapse:
        q["collapse"] = collapse
    if extra:
        q["filter"] = extra
    u = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(u, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as r:
        rows = json.load(r)
    time.sleep(PAUSE_S)
    return rows[1:]

# query-shaped URLs anywhere on the host
qrows = cdx("gazette.govt.nz*", extra="original:.*\\?.*", limit="5000")
shapes = Counter()
for orig, ts, code in qrows:
    shapes[re.sub(r"\d+", "N", orig)] += 1
print("query-shaped rows:", len(qrows))
for s, c in shapes.most_common(30):
    print(c, s[:150])

# notice-page shape census: how are 2018+ notice ids shaped (codes)?
nrows = cdx("gazette.govt.nz/notice/id/*", limit="5000")
codes = Counter()
years = Counter()
for orig, ts, code in nrows:
    m = re.match(r"https?://gazette\.govt\.nz/notice/id/((?:19|20)\d\d)-([a-z]{2})\d+$", orig)
    if m:
        years[m.group(1)] += 1
        codes[m.group(1) + ":" + m.group(2)] += 1
print("notice ids sampled:", len(nrows), "years:", sorted(years))
print("codes per year:", dict(sorted(codes.items())[:40]))
