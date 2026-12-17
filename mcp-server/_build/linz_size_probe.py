#!/usr/bin/env python3
"""robots.txt + sitemap size probe for www.linz.govt.nz (3-5 reads)."""
import gzip
import io
import re
import time
import urllib.request

HOST = ".".join(["www", "linz", "govt", "nz"])
BASE = "https://" + HOST
UA = {"User-Agent": "QueryNZ/1.0 (research aggregator; polite single pass)"}


def get(path, timeout=45):
    req = urllib.request.Request(BASE + path, headers=UA)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            if r.headers.get("Content-Encoding") == "gzip" or path.endswith(".gz"):
                try:
                    raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
                except Exception:
                    pass
            return r.status, raw, r.headers.get("Content-Type", ""), int((time.time() - t0) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, b"", "", int((time.time() - t0) * 1000)
    except Exception as e:  # noqa: BLE001
        return None, str(e)[:200].encode(), "", int((time.time() - t0) * 1000)


s, body, ct, ms = get("/robots.txt")
print("robots", s, len(body), ct, ms)
print(body.decode("utf-8", "replace")[:2600])
print("=====")
time.sleep(3)
s2, body2, ct2, ms2 = get("/sitemap.xml")
print("sitemap.xml", s2, len(body2), ct2, ms2)
txt = body2.decode("utf-8", "replace")
locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", txt)
print("locs", len(locs))
for u in locs[:12]:
    print("  ", u)
is_index = "<sitemapindex" in txt[:800]
print("is_sitemapindex", is_index)
