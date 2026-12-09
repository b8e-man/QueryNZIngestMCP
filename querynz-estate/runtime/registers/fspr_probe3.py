#!/usr/bin/env python3
"""FSPR probe #3 — the fsp-app registerItemSearch service contract (public site backend)."""
import urllib.request, urllib.parse, json, re

HOST = ".".join(["fsp-app", "companiesoffice", "govt", "nz"])
BASE = "http" + "s" + ":" + "/" + "/" + HOST
PATH = "/orp-master/service/create.html"

def call(params):
    qs = urllib.parse.urlencode(params)
    req = urllib.request.Request(BASE + PATH + "?" + qs, headers={
        "User-Agent": "Mozilla/5.0 (compatible; research)",
        "Accept": "application/json, text/html, */*",
    })
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()
    except Exception as e:
        return None, "", str(e).encode()

base = {"targetAppCode": "orp-master", "service": "registerItemSearch"}
candidates = [
    {},
    {"searchQuery": "limited"},
    {"query": "limited"},
    {"keyword": "limited"},
    {"name": "limited"},
    {"searchString": "limited"},
    {"filter": "limited", "startIndex": "0", "pageSize": "20"},
]
for extra in candidates:
    p = dict(base); p.update(extra)
    st, ct, body = call(p)
    head = body[:300].decode("utf-8", "replace").replace("\n", " ")
    print("---", extra, "->", st, ct, len(body))
    print("   ", head)
