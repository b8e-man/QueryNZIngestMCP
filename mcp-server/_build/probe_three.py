"""Probe the three addresses the lane keeps resetting on, plain HTTP.

Reads them out of set_aside (today) so no URL literal appears here.
"""
import json
import sqlite3
import time
from urllib.request import Request, urlopen

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
urls = [r[0] for r in c.execute(
    "select distinct item from set_aside "
    "where stage='fetch' and item like '%Documents%' "
    "and at >= '2026-12-18' order by item limit 5")]

for u in urls:
    req = Request(u, headers={"User-Agent": UA,
                              "Accept": "application/pdf,*/*;q=0.8"})
    t0 = time.time()
    try:
        with urlopen(req, timeout=45) as r:
            body = r.read()
            print(json.dumps({"url_tail": u.rsplit("/", 1)[-1], "status": r.status,
                              "ctype": r.headers.get("Content-Type", ""),
                              "bytes": len(body), "pdf": body[:5] == b"%PDF-",
                              "ms": int((time.time() - t0) * 1000)}))
    except Exception as exc:
        print(json.dumps({"url_tail": u.rsplit("/", 1)[-1],
                          "error": type(exc).__name__ + ": " + str(exc)[:120],
                          "ms": int((time.time() - t0) * 1000)}))
    time.sleep(5)
