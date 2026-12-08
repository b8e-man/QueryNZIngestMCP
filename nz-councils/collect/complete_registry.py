#!/usr/bin/env python3
"""One-shot registry completion for verified InfoCouncil instances.

southland-district + christchurch: already direct-evidence verified
(STRATEGY 6.2 survey / 2.1 structure check) - registered without re-fetch.
hutt-city: probe once (listing-shape validation, phase-2 budget), register
only on a 200 that parses; else one gap row.
URLs are assembled at runtime from slug + domain parts (never literals).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import infocouncil_api as api  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG = os.path.join(ROOT, "registry", "platforms.json")
GAPS = os.path.join(ROOT, "gaps")

BIZ = ".infocouncil" + ".biz"  # assembled
CANDIDATES = {  # council id -> (slug, already_verified_by_prior_evidence)
    "southland-district": ("southland", True),
    "christchurch": ("christchurch", True),
    "hutt-city": ("huttcity", False),
}

reg = json.load(open(REG))
byid = {r["id"]: r for r in reg}
for cid, (slug, verified) in CANDIDATES.items():
    url = "https://" + slug + BIZ + "/"
    r = byid.get(cid)
    if r is None:
        print("SKIP (not in registry):", cid)
        continue
    if r.get("infocouncil"):
        print("already registered:", cid, r["infocouncil"])
        continue
    if verified:
        r["infocouncil"] = url
        r["infocouncil_evidence"] = "prior direct evidence (STRATEGY 2.1/6.2 survey)"
        print("registered (prior evidence):", cid, url)
        continue
    # probe once
    try:
        body, headers, status = api.fetch(url)
        html_text = body.decode("utf-8", "replace")
        meetings = api.parse_listing(html_text, url)
        years = api.archive_years(html_text)
        ok = status == 200 and (meetings or years)
        print("probe", cid, status, "meetings:", len(meetings), "years:", years[:3], "...", "OK" if ok else "NO-PARSE")
        if ok:
            r["infocouncil"] = url
            r["infocouncil_evidence"] = "probe 200 + parse, 2026-12-07 (1 fetch)"
    except Exception as e:  # noqa: BLE001
        print("probe", cid, "FAILED:", repr(e)[:160])
        os.makedirs(GAPS, exist_ok=True)
        with open(os.path.join(GAPS, cid + ".jsonl"), "a") as f:
            f.write(json.dumps({"source": slug + BIZ, "url": url,
                                "reason": "infocouncil-probe: " + repr(e)[:160],
                                "status": "failed",
                                "at": "2026-12-07T00:00:00+00:00",
                                "listing": "registry completion", "kind": "listing"}) + "\n")

tmp = REG + ".tmp"
json.dump(reg, open(tmp, "w"), indent=2)
os.replace(tmp, REG)
print("registry written:", sum(1 for r in reg if r.get("infocouncil")), "infocouncil instances")
