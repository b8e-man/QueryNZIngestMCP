#!/usr/bin/env python3
"""One-off: measure archived-capture coverage of the whitepages listing
universe from landed CDX/CC rows, and where the 9 unchallenged live landings
sat in the old probe order."""
import json
import re
import sys

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

LOC_RE = re.compile(rb"<loc>\s*([^<\s]+)\s*</loc>", re.I)


def norm(u):
    """Address comparison sans scheme, host case, :80, trailing slash."""
    u = u.strip()
    u = re.sub(r"^https?://", "", u, flags=re.I)
    u = re.sub(r"^www\.", "", u, flags=re.I)
    u = u.replace(":80/", "/")
    return u.rstrip("/").lower()

universe = []
for row in dl.read_manifest("whitepages"):
    if row.get("kind") != "sitemap":
        continue
    body = dl.read_doc("whitepages", row["file"])
    for m in LOC_RE.findall(body):
        u = m.decode()
        if "whitepages.co.nz" in u:
            universe.append(norm(u))
U = set(universe)
print("universe:", len(universe), "distinct:", len(U))

wb = set()
nrows = 0
for row in dl.read_manifest("whitepages"):
    if row.get("kind") != "cdx-rows":
        continue
    body = dl.read_doc("whitepages", row["file"]).decode("utf-8", "replace")
    for line in body.splitlines():
        p = line.split(" ")
        if len(p) >= 7:
            nrows += 1
            wb.add(norm(p[2]))
print("whitepages cdx-rows lines:", nrows, "distinct originals:", len(wb))
print("listing URLs with >=1 Wayback capture (landed rows):", len(U.intersection(wb)))

cc = set()
for row in dl.read_manifest("whitepages"):
    if row.get("kind") != "cc-rows":
        continue
    body = dl.read_doc("whitepages", row["file"]).decode("utf-8", "replace")
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
            u = o.get("url") or o.get("filename")
        except Exception:
            u = None
        if u:
            cc.add(norm(u))
print("cc rows distinct urls:", len(cc), "listing overlap:", len(U.intersection(cc)))
print("listing URLs with >=1 archive (wb or cc):", len(U.intersection(wb.union(cc))))

land = set()
for row in dl.read_manifest("whitepages"):
    if row.get("kind") == "listing":
        land.add(norm(row.get("url_final") or row.get("url_asked")))
pos = sorted(order.index(u) for u in land if u in order) if False else sorted(
    universe.index(u) for u in land if u in universe)
print("landed live listings at old-order positions:", pos)
