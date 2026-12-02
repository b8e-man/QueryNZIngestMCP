#!/usr/bin/env python3
"""Verify the two new stanzas load as Corpus objects."""
import sys, yaml
sys.path.insert(0, "/opt/data/qnz-mcp")
from index import Corpus

CFG = yaml.safe_load(open("/opt/data/qnz-mcp/corpora.yaml"))
print("total corpora in yaml:", len(CFG["corpora"]))
for name in ("estate-public_sector_organisations", "estate-companies_office_statistics"):
    cfg = CFG["corpora"][name]
    c = Corpus(name, cfg)
    c.reload()
    fr = c.freshness()
    sch = c.schema()
    print("%s: records=%s date_from=%s date_to=%s sha=%s fields=%d" % (
        name, fr["records"], fr["date_from"], fr["date_to"],
        sch["schema_hash"], len(sch["fields"])))
    print("   sample ids:", [r["id"][:40] for r in c.records[:3]])
    print("   fields:", sch["fields"])
