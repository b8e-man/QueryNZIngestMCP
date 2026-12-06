#!/usr/bin/env python3
"""Gazette sizing walk, Wayback route: the live host is HELD (HTTP 403 block,
2026-12-06T09:02:43Z, gap-rowed). Ruling 141: a hold means find another way,
not retry. The Gazette's own issue-listing pages, as the Internet Archive
holds them, give the per-year issue counts. web.archive.org only; paced."""
import datetime as dt
import json
import os
import sys
import urllib.parse

HERE = "/opt/data/querynz-estate/runtime"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or os.path.join(HERE, "live")
sys.path.insert(0, HERE)
from support import fetchgate as fg

OUT = "/opt/data/querynz-estate/runtime/gazette_sizing_20261206.jsonl"
pacer = fg.Pacer()

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def get(url):
    d = fg.check(url)
    if not d.allowed:
        print("gate refused:", url, d.reason)
        return None
    try:
        f = fg.open_url(url, pacer=pacer, timeout=60)
    except fg.Refused as e:
        print("REFUSED:", url, str(e)[:120])
        return None
    why = fg.looks_challenged(f.status, f.body, f.headers)
    print(f.status, len(f.body), why or "", url[:140])
    if f.status == 200 and not why:
        return f.body
    return None

# 1) what issue-listing shapes does the Archive hold?
q = urllib.parse.urlencode({
    "url": "gazette.govt.nz/issues*",
    "output": "json",
    "collapse": "urlkey",
    "fl": "original,timestamp,statuscode",
    "limit": "3000",
})
body = get("https://web.archive.org/cdx/search/cdx?" + q)
if body is None:
    sys.exit(1)
rows = json.loads(body)
print("cdx rows:", len(rows) - 1)
from collections import Counter
shapes = Counter()
for r in rows[1:]:
    o = r[0]
    # crude shape: strip digits
    import re
    shapes[re.sub(r"\d+", "N", o)] += 1
for s, c in shapes.most_common(25):
    print(c, s)
open("/tmp/gaz_issues_cdx.json", "w").write(json.dumps(rows))
with open(OUT, "a") as fo:
    fo.write(json.dumps({"url": "https://web.archive.org/cdx/search/cdx?" + q,
                         "what": "cdx urlkey census of gazette.govt.nz/issues*",
                         "rows": len(rows) - 1, "at": now()}) + "\n")
