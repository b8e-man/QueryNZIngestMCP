#!/usr/bin/env python3
"""Normalize the FSPR manifest rows to the served-index shape.

Idempotent; run after ANY capture run that landed old-shape rows (runs started
before the 2026-12-09 landing-shape patch):
  1. top-level `file` + `fetched_at` filled from the capture block (the served
     index resolves bytes/stamps from these keys),
  2. enrichment rows get unique ids (`<fsp>#detail` / `<fsp>#services`) so
     every fragment's bytes stay downloadable (duplicate ids would merge at
     load and hide the later rows' capture).
The corpus has never been mounted (no sidecar, no seq issued), so rewriting
ids here is safe. Asserts: line count unchanged, every row has file+id, all
file paths exist, ids unique after normalization.
"""
import json, os, shutil, sys

MAN = "/opt/data/querynz-estate/sources/fspr/manifest.jsonl"
SUFFIX = {"fspr-provider-detail": "#detail",
          "fspr-provider-services": "#services"}

rows = [json.loads(l) for l in open(MAN)]
n0 = len(rows)
changed = 0
for r in rows:
    cap = r.get("capture") or {}
    if not r.get("file") and cap.get("path"):
        r["file"] = cap["path"]
        changed += 1
    if not r.get("fetched_at") and cap.get("fetched_at"):
        r["fetched_at"] = cap["fetched_at"]
        changed += 1
    suf = SUFFIX.get(r.get("kind"))
    if suf and r.get("id") and not str(r["id"]).endswith(suf):
        r["id"] = r["id"] + suf
        changed += 1

# asserts
ids = [r.get("id") for r in rows]
assert len(rows) == n0, "line count moved"
assert all(ids), "row without id"
assert len(set(ids)) == len(ids), "duplicate ids after normalization"
no_file = [r["id"] for r in rows if not r.get("file")]
missing = [r["id"] for r in rows
           if r.get("file") and not os.path.exists(r["file"])]
assert not no_file, "rows without file: %s" % no_file[:5]
assert not missing, "rows whose file is missing on host: %s" % missing[:5]

shutil.copy2(MAN, MAN + ".bak-20261209")
tmp = MAN + ".tmp"
with open(tmp, "w") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
os.replace(tmp, MAN)
print("normalized %d rows (%d keys fixed), %d unique ids, backup .bak-20261209"
      % (n0, changed, len(set(ids))))
