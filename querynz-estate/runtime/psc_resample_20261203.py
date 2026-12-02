#!/usr/bin/env python3
"""Even-spread historical re-sample for public_sector_organisations (2026-12-03).

The 2026-11-29 gather landed the OLDEST 6 archive versions of the PSC list
(clustered Sep 2022 - Jan 2023) because slice()/oldest-first was used before the
spread() fix. This re-runs ONLY the archive step (never the live step, so no
spurious same-day live-* list version is minted) and re-samples each extractor-
bearing list evenly across ALL archived years, replacing the clustered rows.

Reuses the gather module's own fetch/land/extract helpers so the row shapes are
identical. manifest org rows keyed by id: prior live-* rows kept, prior wayback-*
rows for the re-sampled lists dropped, the even spread written in their place.
"""
import datetime as dt
import json
import os
import sys
import time

sys.path.insert(0, "/opt/data/querynz-estate/runtime")
import public_sector_organisations_gather as G
from support import db

NSAMPLE = 8
LIST_SOURCES = {
    "psc-central-government-organisations",
    "psc-crown-entities",
    "psc-how-public-sector-is-organised",
    "psc-machinery-of-government-change-guidance",
    "treasury-commercial-portfolio",
    "treasury-types-of-companies-and-entities",
    "moj-courts",
    "moj-tribunals",
    "moj-list-of-courts",
    "moj-list-of-courts-district-courts",
}

t0 = time.monotonic()
conn = db.connect(db.OWNER_KEY, "querynz_v4")

new_org_rows = []
new_doc_rows = []
report = {}

for list_source, url in G.LIVE:
    if list_source not in LIST_SOURCES:
        continue
    vers = G.cdx_versions(url, limit=1000)
    picks = G.spread(vers, NSAMPLE)
    got = 0
    for ts, orig in picks:
        snap = "https://web.archive.org/web/%sid_/%s" % (ts, orig)
        time.sleep(G.PAUSE_S)
        body, hdr, why = G.fetch(snap, timeout=90)
        if body is None:
            G.gap_row(list_source, snap, why, hdr.get("status"))
            print("  FAIL %s %s %s" % (list_source, ts, why), flush=True)
            continue
        fetched = dt.datetime.strptime(ts, "%Y%m%d%H%M%S").replace(
            tzinfo=dt.timezone.utc).isoformat()
        lv = "wayback-%s" % ts
        ref, new, path = G.land_doc(body, orig, conn, list_source, lv,
                                    archive=True, fetched_at=fetched,
                                    content_type=(hdr.get("content_type") or "text/html"))
        with conn.transaction():
            conn.execute("INSERT INTO docs.names (sha256, name, kind) VALUES (%s,%s,%s) "
                         "ON CONFLICT DO NOTHING", (ref.sha256, snap, "wayback"))
        G.meta_row(orig, dict(hdr, fetched_at=fetched), ref, path, list_source, lv, True)
        text = body.decode("utf-8", "replace")
        orgs = [] if G.is_challenge(body) else G.extractors(list_source, text, orig)
        for o in orgs:
            new_org_rows.append(G.org_row(list_source, lv, orig, ref, o, True))
        got += len(orgs)
        print("  landed %-45s %s orgs=%d new=%s" % (list_source, ts, len(orgs), new),
              flush=True)
    report[list_source] = {"archive_versions_found": len(vers),
                           "sampled": [ts for ts, _ in picks],
                           "org_rows": got}
    print("%s: %d/%d versions, %d org rows" % (list_source, len(picks), len(vers), got),
          flush=True)

# ---- rebuild the manifest: keep prior live rows, drop prior wayback rows ----
prior_live, prior_wb = [], []
if os.path.exists(G.MANIFEST):
    with open(G.MANIFEST, encoding="utf-8") as f:
        for l in f:
            if not l.strip():
                continue
            r = json.loads(l)
            if "list_version" not in r:
                continue                      # doc row (shouldn't be here)
            if str(r.get("list_version", "")).startswith("wayback-") \
                    and r.get("list_source") in LIST_SOURCES:
                prior_wb.append(r)            # dropped (replaced by even spread)
            else:
                prior_live.append(r)

merged = {}
for r in prior_live:
    merged[r.get("id")] = r
for r in new_org_rows:
    merged[r["id"]] = r

tmp = G.MANIFEST + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    for r in merged.values():
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
os.replace(tmp, G.MANIFEST)

conn.close()
print(json.dumps({"kept_live": len(prior_live), "dropped_wayback": len(prior_wb),
                  "new_wayback_org_rows": len(new_org_rows),
                  "manifest_total": len(merged),
                  "seconds": round(time.monotonic() - t0, 1),
                  "per_list": report}, indent=1))
