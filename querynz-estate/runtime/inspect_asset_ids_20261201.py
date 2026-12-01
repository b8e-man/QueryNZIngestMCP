import json

path = "/opt/data/court-scraper/corpus_asset_ids.jsonl"
rows = []
with open(path) as f:
    for line in f:
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
print("rows:", len(rows))
if rows:
    print("keys:", sorted(rows[0].keys()))
    for r in rows[:3]:
        print(" ", {k: str(v)[:70] for k, v in r.items()})
# search for the named citations/numbers
import re
for r in rows:
    blob = json.dumps(r).lower()
    if "3892" in blob or "3958" in blob or "nzenvc" in blob or "nzera-448" in blob or "nzera_448" in blob:
        print("HIT:", {k: str(v)[:80] for k, v in r.items()})
