import json

def first(path):
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                return json.loads(line)
    return None

r = first("/opt/data/court-scraper/records.jsonl")
print("court-scraper records keys:", sorted(r.keys()) if r else None)
if r:
    for k in ("url", "citation", "case_name", "title", "court", "date", "judgment_date", "text"):
        v = r.get(k)
        if v is not None:
            print(" ", k, "=", str(v)[:90])

m = first("/opt/data/news-scrapers/data/odt.co.nz/manifest.jsonl")
print("news manifest keys:", sorted(m.keys()) if m else None)

j = first("/opt/data/court-scraper/data/mlc_data_records.jsonl")
print("mlc keys:", sorted(j.keys()) if j else None)
