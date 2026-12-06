#!/usr/bin/env python3
"""Gazette sizing walk probe, step 1: can we read gazette.govt.nz, and where
are the issue listings? Reads through the estate fetch gate, 5 s floor,
off-peak. A challenge is a failed read: logged to the gap ledger, stop."""
import datetime as dt
import json
import os
import sys

HERE = "/opt/data/querynz-estate/runtime"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or os.path.join(HERE, "live")
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
sys.path.insert(0, HERE)

from support import fetchgate as fg

GAPS = "/opt/data/querynz-estate/gaps/gazette-notices.jsonl"
OUT = "/opt/data/querynz-estate/runtime/gazette_sizing_20261206.jsonl"

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def gap_row(url, why, detail=""):
    row = {"source": "gazette.govt.nz", "url": url, "reason": why,
           "detail": detail, "status": "open", "at": now()}
    with open(GAPS, "a") as f:
        f.write(json.dumps(row) + "\n")
    return row

pacer = fg.Pacer()
results = []
for url in ["https://gazette.govt.nz/"]:
    d = fg.check(url)
    if not d.allowed:
        print("gate refused:", d.reason)
        sys.exit(2)
    try:
        f = fg.open_url(url, pacer=pacer)
    except fg.Refused as e:
        gap_row(url, "challenge", str(e)[:200])
        print("CHALLENGE/REFUSED:", e)
        sys.exit(1)
    body = f.body
    why = fg.looks_challenged(f.status, body, f.headers)
    print(url, "->", f.status, len(body), "bytes; challenge:", why)
    if why:
        gap_row(url, "challenge", why)
        sys.exit(1)
    with open(OUT, "a") as fo:
        fo.write(json.dumps({"url": url, "status": f.status, "bytes": len(body),
                             "sha256": f.sha256, "at": now()}) + "\n")
    # keep the home page bytes for nav parsing
    open("/tmp/gaz_home.html", "wb").write(body)
    results.append((url, f.status, len(body)))
