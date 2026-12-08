import csv, json, re

ids = set()
for f in ["data/external/gets-award-notices.csv", "data/external/gets-award-notices-historic.csv"]:
    with open(f, newline="", encoding="cp1252", errors="replace") as fh:
        r = csv.DictReader(fh)
        cols = r.fieldnames
        n = 0
        idcol = next((c for c in cols if c.strip().lstrip('﻿').lower() in ("rfx id", "rfx_id")), None)
        for row in r:
            n += 1
            v = row.get(idcol)
            if v and re.fullmatch(r"\d{6,9}", str(v).strip()):
                ids.add(str(v).strip())
    print(f, "rows:", n, "cols:", list(cols)[:8])

print("unique RFX IDs in award CSVs:", len(ids))

done_ok = set()
for line in open("done.jsonl"):
    if not line.strip():
        continue
    d = json.loads(line)
    if d.get("status") == "ok":
        m = re.search(r"id=(\d+)", d["url"])
        if m:
            done_ok.add(m.group(1))
print("done ok pages:", len(done_ok))
print("overlap with award CSVs:", len(ids & done_ok))
print("to fetch:", len(ids - done_ok))
