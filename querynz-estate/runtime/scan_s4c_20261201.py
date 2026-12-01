import json, re

PAT = re.compile(r"qldc\.govt\.nz|wcc\.govt\.nz|mpdc\.govt\.nz|sdc\.govt\.nz|wrc\.govt\.nz|ecan\.govt\.nz|chatham.*govt\.nz|waikatoregional|southlanddc|matamata-piako", re.I)
CAND = re.compile(r"candidate|return|election|nomination", re.I)

for path in ["/opt/data/news-scrapers/data/ecan.govt.nz/manifest.jsonl",
             "/opt/data/querynz-estate/sources/local_elections/manifest.jsonl"]:
    print("==", path)
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            names = [str(r.get("url") or ""), str(r.get("name") or "")]
            names += [str(u.get("url") or "") for u in (r.get("urls") or []) if isinstance(u, dict)]
            names += [str(x) for x in (r.get("names") or [])]
            addrs = [x for x in names if "://" in x and PAT.search(x)]
            if addrs:
                mark = "CAND" if any(CAND.search(a) for a in addrs) else "   "
                print(" ", mark, addrs[0][:110])
