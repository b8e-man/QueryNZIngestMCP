#!/usr/bin/env python3
"""Fetch the Archive's newest good copy of the Gazette's own /issues index
page and inspect its shape: does it list issues per year, paginate, link
per-year pages? Wayback-rescue pattern, 5 s pace."""
import json
import re
import time
import urllib.request

UA = "QueryNZ/1.0 (research aggregator; contact: admin@followthemoney.nz)"
PAUSE_S = 5.0

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        b = r.read()
    time.sleep(PAUSE_S)
    return b

# newest snapshot of the index
b = get("https://web.archive.org/web/20250118075032id_/https://gazette.govt.nz/issues")
open("/tmp/gaz_issues_index.html", "wb").write(b)
print("index bytes:", len(b))
t = b.decode("utf-8", "replace")
# links on the page
links = sorted(set(re.findall(r'href="([^"]*(?:issues|issue)[^"]*)"', t)))
for l in links[:40]:
    print("LINK:", l[:160])
# year words
years = sorted(set(re.findall(r'\b(19\d\d|20[0-3]\d)\b', t)))
print("YEARS SEEN:", years[:80])
print("has next/pager:", re.findall(r'(?i)(next|older|page\s*\d+|pagination)', t)[:10])
