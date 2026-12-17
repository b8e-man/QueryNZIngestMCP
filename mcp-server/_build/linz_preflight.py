#!/usr/bin/env python3
"""Offline pre-flight for the estate-linz mount: the config's path_root must
resolve every landed row's `file` (the download path's only failure mode that
records()/get() never show)."""
import json
import os
import sys

import yaml

CFG = "/opt/data/qnz-mcp/corpora.yaml"
with open(CFG) as f:
    cfg = yaml.safe_load(f)
corp = (cfg.get("corpora") or cfg)
spec = corp["estate-linz"] if "estate-linz" in corp else None
if spec is None:
    sys.exit("estate-linz missing from corpora.yaml")
print("label:", spec["label"])
print("record_file:", spec["record_file"], "exists:", os.path.exists(spec["record_file"]))
print("path_root:", spec["path_root"], "exists:", os.path.exists(spec["path_root"]))
rows = [json.loads(l) for l in open(spec["record_file"]) if l.strip()]
miss = []
for r in rows:
    p = os.path.join(spec["path_root"], r.get("file") or "")
    if not os.path.exists(p):
        miss.append((r.get("urls", [{}])[0].get("url", "?")[-40:], r.get("file")))
print(f"rows {len(rows)}; files missing {len(miss)}")
for m in miss[:5]:
    print("  MISS", m)
print("total corpora in config:", len(corp))
