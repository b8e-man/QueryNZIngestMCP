#!/usr/bin/env python3
"""Disk-truth probe for the 8 corpora that fail on the live server (2026-12-01).
Fresh Corpus objects from disk: if these all pass, the fault is in the live
process's memory and a restart fixes it; failures here mean data repair."""
import sys
import traceback

sys.path.insert(0, "/opt/data/qnz-mcp")
import yaml
from index import Corpus

BREAKERS = ["parliament-wayback", "estate-courts-finder",
            "estate-real_estate_authority", "estate-settlement_commitments",
            "estate-news", "estate-comments", "estate-substack", "estate-worksafe"]
CFG = yaml.safe_load(open("/opt/data/qnz-mcp/corpora.yaml"))
for name in BREAKERS:
    cfg = CFG["corpora"][name]
    try:
        c = Corpus(name, cfg)
        c.reload()
        fr = c.freshness()
        c.schema()
        print("OK   %-32s records=%s" % (name, fr.get("records")), flush=True)
    except Exception as e:
        print("FAIL %-32s %s: %s" % (name, type(e).__name__, e), flush=True)
        traceback.print_exc()
print("DONE")
