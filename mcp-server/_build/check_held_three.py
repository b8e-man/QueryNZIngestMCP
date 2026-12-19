"""For each failing address today: its order id, and whether we already hold
that document under another address (numeric-id match across live + quarantine
manifests)."""
import glob
import json
import os
import re
import sqlite3

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
SRC = "/opt/data/querynz-estate/sources/tenancy_tribunal"

c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
rows = list(c.execute(
    "select distinct item from set_aside where stage='fetch' "
    "and item like '%Documents%' and at >= '2026-12-18' order by item"))

targets = []
for (u,) in rows:
    r = c.execute("select order_id, document, published_date from orders where source_url=?",
                  (u,)).fetchone()
    targets.append({"url": u, "order_id": r[0] if r else None,
                    "document": r[1] if r else None,
                    "published": str(r[2]) if r else None})

num = lambda s: re.search(r"/(\d+)-", s or "")
ids = {num(t["url"]).group(1) for t in targets if num(t["url"])}

files = sorted(glob.glob(os.path.join(SRC, "manifest*.jsonl")))
print("manifest files:", [(os.path.basename(f), os.path.getsize(f)) for f in files])

hits = {}
for f in files:
    with open(f, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not any(i in line for i in ids):
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            blob = json.dumps(row)
            for i in ids:
                if i in blob:
                    hits.setdefault(i, []).append(
                        {"file": os.path.basename(f),
                         "order_id": row.get("order_id"),
                         "doc": (row.get("document") or "")[:16],
                         "url_tail": str(row.get("source_url") or row.get("url_final") or "").rsplit("/", 1)[-1]})

for t in targets:
    i = num(t["url"]).group(1)
    print(json.dumps({"order_id": t["order_id"], "published": t["published"],
                      "document": (t["document"] or "")[:16],
                      "doc_id": i, "held_elsewhere": hits.get(i, [])}))
