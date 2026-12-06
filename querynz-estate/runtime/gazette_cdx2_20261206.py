#!/usr/bin/env python3
"""CDX pass 2: query-shaped issue listings + the /issues index + how many
issues* rows exist in total. Wayback-rescue pattern, 5 s pace."""
import json
import time
import urllib.parse
import urllib.request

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

# query-shaped issue pages (year filters etc.)
qrows = cdx("gazette.govt.nz/issues*", extra="original:.*\\?.*")
print("query-shaped issues rows:", len(qrows))
from collections import Counter
shapes = Counter()
for orig, ts, code in qrows:
    import re
    shapes[re.sub(r"\d+", "N", orig)] += 1
for s, c in shapes.most_common(20):
    print(c, s)
for r in qrows[:10]:
    print(r)

# total count of distinct /issues/N
nrows = cdx("gazette.govt.nz/issues/*", limit="50000")
print("distinct /issues/N urls:", len(nrows))
nums = []
for orig, ts, code in nrows:
    m = orig.rsplit("/", 1)[-1]
    if m.isdigit():
        nums.append(int(m))
print("min, max issue n:", min(nums), max(nums), "count:", len(nums))
json.dump(sorted(nums), open("/tmp/gaz_issue_nums.json", "w"))

# the /issues index page: does the archive hold a good snapshot?
idx = cdx("gazette.govt.nz/issues", collapse=None)
print("index snapshots:", idx[:8])
