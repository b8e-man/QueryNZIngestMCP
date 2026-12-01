import json, collections

# sample pb_index rows (parliament-hansard-index)
rows = []
with open("/opt/data/parliament-scraper/data/pb_index.jsonl") as f:
    for line in f:
        rows.append(json.loads(line))
print("pb_index rows:", len(rows))
hosts = collections.Counter()
for r in rows:
    u = r.get("url", "")
    hosts[u.split("/")[2] if "://" in u else "?"] += 1
print("hosts:", dict(hosts))
for r in rows[:5]:
    print(" ", r.get("url"), "| lastmod:", r.get("lastmod"))
# any hansard.parliament.nz transcript-ish rows?
trans = [r for r in rows if "hansard.parliament.nz" in (r.get("url") or "")]
print("hansard.parliament.nz rows in pb_index:", len(trans))
for r in trans[:5]:
    print(" ", r.get("url"), "| lastmod:", r.get("lastmod"))

# courts-era 2026 coverage: NZERA numbers held
import re
nums = set()
years = collections.Counter()
with open("/opt/data/querynz-estate/sources/courts-era/manifest.jsonl") as f:
    for line in f:
        r = json.loads(line)
        for name in (r.get("names") or []):
            m = re.search(r"(20\d\d)[_-]NZERA[_-]([A-Z]?)(\d+)", name, re.I)
            if m:
                years[m.group(1)] += 1
                if m.group(1) == "2026":
                    nums.add(int(m.group(3)))
print("courts-era NZERA rows by year:", dict(sorted(years.items())))
print("2026 NZERA numbers held:", len(nums), "min/max:", (min(nums), max(nums)) if nums else None)
print("2026 nums:", sorted(nums))
