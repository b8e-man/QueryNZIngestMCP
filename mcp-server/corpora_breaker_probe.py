#!/usr/bin/env python3
"""Find which corpus breaks the corpora() inventory (2026-12-01).
Mirrors the corpora() handler per corpus: Corpus(name, cfg) -> reload() ->
freshness() -> schema(), catching every exception per corpus.
Run from /opt/data/qnz-mcp so `import index` resolves.
"""
import json
import sys
import traceback

sys.path.insert(0, "/opt/data/qnz-mcp")
import yaml
import index
from index import Corpus

CFG = yaml.safe_load(open("/opt/data/qnz-mcp/corpora.yaml"))
results = []
for name, cfg in CFG["corpora"].items():
    try:
        c = Corpus(name, cfg)
        c.reload()
        fr = c.freshness()
        sch = c.schema()
        results.append((name, "OK", fr.get("records")))
        print("OK   %-40s records=%s" % (name, fr.get("records")), flush=True)
    except Exception as e:
        results.append((name, "FAIL", "%s: %s" % (type(e).__name__, e)))
        print("FAIL %-40s %s: %s" % (name, type(e).__name__, e), flush=True)
        traceback.print_exc()

fails = [r for r in results if r[1] == "FAIL"]
print("\nSUMMARY: %d corpora, %d failed" % (len(results), len(fails)))
for r in fails:
    print("  ", r)
