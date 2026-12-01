#!/usr/bin/env python3
"""Probe recon (measure-only): fetch each of the 27 case abstract pages ONCE
from the current site, spaced, and compare to the estate's held copy.
Prints status/size/sha; writes NOTHING."""
import hashlib, json, re, sys, time, urllib.request

UA = "QueryNZ/1.0 (research aggregator; contact: admin@followthemoney.nz)"
CASES = [32881,32888,12628,42982,32883,32813,32846,53270,32882,22794,22802,
         42921,32885,42897,42917,32807,42923,42894,42918,32893,42925,32891,
         42922,32892,22774,43075,43069]
BASE = "https://decisions.dotnous.com/reaa/v2/abstract.aspx?case="
MAN = "/opt/data/querynz-estate/sources/real_estate_authority/manifest.jsonl"

held = {}
for line in open(MAN):
    r = json.loads(line)
    for u in r.get("urls", []):
        m = re.search(r"case=(\d+)", u.get("url", "") or "")
        if m:
            held[int(m.group(1))] = r["sha256"]

print("held count:", len(held))
out = []
for i, c in enumerate(CASES):
    url = BASE + str(c)
    if i:
        time.sleep(4)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=45) as r:
            body = r.read()
            status = r.status
            ct = r.headers.get("Content-Type")
            lm = r.headers.get("Last-Modified")
            et = r.headers.get("ETag")
            final = r.geturl()
    except urllib.error.HTTPError as e:
        out.append((c, e.code, 0, None, None, None, None, "HTTPError"))
        print(f"case={c} http={e.code} ERROR")
        continue
    except Exception as e:
        out.append((c, None, 0, None, None, None, None, type(e).__name__))
        print(f"case={c} ERR {type(e).__name__}: {e}")
        continue
    sha = hashlib.sha256(body).hexdigest()
    same = (sha == held.get(c))
    print(f"case={c} http={status} size={len(body)} sha={sha[:16]} held_match={same} lm={lm} etag={et} final={final}")
    out.append((c, status, len(body), sha, same, lm, et, ct))
print("\nSUMMARY same:", sum(1 for o in out if o[4] is True), "/", len(CASES))
print("differ/gone:", [(o[0], o[1], o[4]) for o in out if o[4] is not True])
