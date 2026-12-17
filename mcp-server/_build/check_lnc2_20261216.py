import json, os, collections

def load(p):
    rows = []
    for i, l in enumerate(open(p), 1):
        l = l.strip()
        if not l:
            continue
        try:
            rows.append(json.loads(l))
        except Exception as e:
            print("bad line", i, str(e)[:80])
    return rows

fm = load("/opt/data/querynz-estate/sources/fma/manifest.jsonl")
print("fma rows:", len(fm))
print("row keys:", sorted(fm[0].keys()))
# distinct sha256 among rows whose address mentions enforcement/cases
case_rows = [r for r in fm if "enforcement/cases" in json.dumps(r)]
print("enforcement/cases rows:", len(case_rows))
h = collections.Counter(r.get("sha256", "") for r in case_rows)
print("distinct sha256:", len(h), h.most_common(5))
# show a few rows verbatim
for r in case_rows[-3:]:
    print(json.dumps(r)[:300])

print()
ws = load("/opt/data/querynz-estate/sources/worksafe/manifest.jsonl")
print("worksafe rows:", len(ws))
for r in ws[-8:]:
    print(json.dumps(r)[:260])
