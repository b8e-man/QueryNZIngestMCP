#!/usr/bin/env python3
"""Repair the FSPR services views.

1. Quarantines the 8 pre-fix `fspr-provider-services` rows (their stored
   response was the general-panel shell, not the Financial Services panel)
   — rows + raw bytes kept, reason annotated, never deleted.
2. For every provider already detailed (state.details_done) fetches ONLY the
   Financial Services tab (Equals -> detail nav -> tabSelect), asserts the
   response really is the panel (marker: 'registered to provide' / 'no
   financial services'), and lands the row in the current served shape
   (id <fsp>#services, file, fetched_at, capture block). No detail fragment
   is re-fetched (nothing fetched twice).

Run AFTER normalize_manifest.py. Idempotent-ish: re-running re-fetches
services for providers whose row is absent (already-landed good rows are
skipped by an id check).
"""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capture

MAN = capture.MANIFEST_F
QUAR = os.path.join(capture.SRC, "manifest-quarantine-20261209.jsonl")
MARKERS = ("registered to provide", "no financial services")

rows = [json.loads(l) for l in open(MAN)]
bad = [r for r in rows if r.get("kind") == "fspr-provider-services"]
assert len(bad) == 8, "expected exactly 8 pre-fix services rows, found %d" % len(bad)
kept = [r for r in rows if r.get("kind") != "fspr-provider-services"]
with open(QUAR, "a") as q:
    for r in bad:
        r["withdrawn"] = True
        r["withdrawn_reason"] = ("services tab response was the general-panel "
                                 "shell (pre-fix fetch 2026-12-08); re-fetched "
                                 "2026-12-09")
        q.write(json.dumps(r, ensure_ascii=False) + "\n")
tmp = MAN + ".tmp"
with open(tmp, "w") as f:
    for r in kept:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
os.replace(tmp, MAN)
print("quarantined %d pre-fix services rows; manifest now %d rows"
      % (len(bad), len(kept)))

have = {r.get("id") for r in kept if r.get("kind") == "fspr-provider-detail"}
providers = {}
for r in kept:
    if r.get("kind") == "fspr-provider" and r.get("fsp_number"):
        providers[r["fsp_number"]] = r.get("name")
targets = [f for f in have]
need = [f.replace("#detail", "") for f in targets
        if (f.replace("#detail", "") + "#services") not in
        {x.get("id") for x in kept}]
print("providers detailed: %d, services to fetch: %d" % (len(targets), len(need)))

lane = capture.Lane(0.5)
inst = None
landed = 0
for fsp in need:
    try:
        if inst is None:
            inst = capture.Instance(lane)
        frag = inst.search(fsp, "Equals")
        m = capture.ROW_RE.search(frag)
        if not m:
            capture.gap_row("services:" + fsp, "no row in Equals query fragment")
            continue
        st, hdrs, body, final_url = inst.detail_nav(m.group("cb"))
        dfrag = body.decode("utf-8", "replace")
        if "FSP Details" not in dfrag:
            capture.gap_row("services:" + fsp,
                            "no detail view in nav response (%d bytes)" % len(body))
            inst = None
            continue
        svc_txt, svc_meta = capture.fetch_services(lane, final_url, dfrag)
        if svc_txt is None:
            capture.gap_row("services:" + fsp, str(svc_meta))
            continue
        low = svc_txt.lower()
        if not any(k in low for k in MARKERS):
            capture.gap_row("services:" + fsp,
                            "tab response is not the services panel (%d bytes)"
                            % len(svc_txt))
            inst = None
            continue
        sbody = svc_txt.encode("utf-8", "replace")
        ssha, spath = capture.store_bytes(sbody)
        capture.manifest_append({
            "id": fsp + "#services",
            "kind": "fspr-provider-services",
            "fsp_number": fsp,
            "name": providers.get(fsp),
            "detail": True,
            "collected": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "file": spath,
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "capture": {
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "url": svc_meta.get("url", ""),
                "http_status": svc_meta.get("status"),
                "sha256": ssha,
                "path": spath,
                "bytes": len(sbody),
                "content_type": svc_meta.get("headers", {}).get("Content-Type", ""),
            },
        })
        landed += 1
        if landed % 5 == 0:
            print("services repaired:", landed)
    except Exception as e:
        capture.gap_row("services:" + str(fsp), "repair failed: " + str(e)[:120])
        inst = None
print("repair done: %d services rows landed, %d gap rows outstanding"
      % (landed, len(need) - landed))
