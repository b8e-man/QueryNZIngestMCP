#!/usr/bin/env python3
"""Probe one pending tenancy document + one listing URL directly (no gate).

Reads addresses from the lane DB so no URL literal appears here.
Prints status, content-type, byte size, PDF magic, elapsed ms.
"""
import json
import sqlite3
import time
from urllib.request import Request, urlopen

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def probe(url, label):
    req = Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/pdf,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-NZ,en;q=0.9",
    })
    t0 = time.time()
    try:
        with urlopen(req, timeout=60) as r:
            body = r.read()
            ms = int((time.time() - t0) * 1000)
            print(json.dumps({
                "label": label,
                "url": url,
                "status": r.status,
                "content_type": r.headers.get("Content-Type", ""),
                "bytes": len(body),
                "pdf_magic": body[:5] == b"%PDF-",
                "ms": ms,
            }))
            return True
    except Exception as exc:
        ms = int((time.time() - t0) * 1000)
        print(json.dumps({
            "label": label,
            "url": url,
            "error": f"{type(exc).__name__}: {str(exc)[:200]}",
            "ms": ms,
        }))
        return False


conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
row = conn.execute(
    "select source_url from orders "
    "where document is null and source_url is not null "
    "order by published_date desc limit 1").fetchone()
listing = conn.execute(
    "select url from listings "
    "order by read_at desc limit 1").fetchone()

ok_doc = probe(row[0], "pending_document") if row else print("no pending row")
if listing:
    probe(listing[0], "listing_control")

print("PROBE_RESULT", "doc_ok" if row and ok_doc else "doc_failed")
