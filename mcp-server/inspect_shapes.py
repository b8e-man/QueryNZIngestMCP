#!/usr/bin/env python3
import json, sys
sys.path.insert(0, "/opt/data/qnz-mcp")
import yaml
from index import Corpus

def keys(path):
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                return sorted(json.loads(line).keys())

files = {
 "worksafe": "/opt/data/querynz-estate/sources/worksafe/manifest.jsonl",
 "real_estate_authority": "/opt/data/querynz-estate/sources/real_estate_authority/manifest.jsonl",
 "companies_office": "/opt/data/querynz-estate/sources/companies_office_statistics/manifest.jsonl",
 "psc": "/opt/data/querynz-estate/sources/public_sector_organisations/manifest.jsonl",
 "courts": "/opt/data/court-scraper/records.jsonl",
 "estate_tenders": "/opt/data/gets-scraper/data/external_manifest.jsonl",
}
for name, p in files.items():
    try:
        print(name, "->", keys(p))
    except Exception as e:
        print(name, "ERR", e)

# count top-level url presence in CO and PSC
for name in ("companies_office", "psc"):
    have = tot = 0
    for line in open(files[name]):
        line = line.strip()
        if not line:
            continue
        tot += 1
        if json.loads(line).get("url"):
            have += 1
    print(name, "top-level url: %d/%d" % (have, tot))

# test Corpus loads
CFG = yaml.safe_load(open("/opt/data/qnz-mcp/corpora.yaml"))
co_cfg = dict(CFG["corpora"]["estate-tenders"])
co_cfg.update({
    "id_field": "url",
    "date_field": ["fetched_at", "landed_at"],
    "file_fields": ["file"],
    "text_fields": ["names", "urls"],
    "record_file": "/opt/data/querynz-estate/sources/companies_office_statistics/manifest.jsonl",
    "path_root": "/opt/data/querynz-estate/sources/companies_office_statistics",
})
print("\n--- CO with id_field=url ---")
try:
    c = Corpus("estate-companies_office_statistics", co_cfg)
    print("loaded ok records=", len(c.records), "ids=", [r["id"] for r in c.records])
except Exception as e:
    print("RAISED", type(e).__name__, e)

co_cfg2 = dict(co_cfg)
co_cfg2["id_field"] = "sha256"
print("\n--- CO with id_field=sha256 ---")
try:
    c = Corpus("estate-companies_office_statistics", co_cfg2)
    print("loaded ok records=", len(c.records), "ids=", [r["id"][:16] for r in c.records])
except Exception as e:
    print("RAISED", type(e).__name__, e)
