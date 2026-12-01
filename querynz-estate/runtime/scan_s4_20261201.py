import json, glob, collections

COUNCILS = {
    "Waikato Regional": ["waikatoregion", "waikato regional"],
    "Environment Canterbury": ["ecan", "environmentcanterbury", "environment canterbury"],
    "Chatham Islands": ["chatham", "chathamislands"],
    "Matamata-Piako": ["matamata", "piako"],
    "Southland District": ["southland", "southlanddistrict"],
    "Wellington City": ["wellingtoncity", "wellington city"],
    "Queenstown-Lakes": ["queenstown", "qldc", "queenstownlakes"],
}

stores = {
    "estate-candidate_returns": "/opt/data/querynz-estate/sources/candidate_returns/manifest.jsonl",
    "estate-local_elections": "/opt/data/querynz-estate/sources/local_elections/manifest.jsonl",
}
hits = collections.defaultdict(list)
for corpus, path in stores.items():
    with open(path) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            names = [str(r.get("url") or ""), str(r.get("name") or "")]
            names += [str(u.get("url") or "") for u in (r.get("urls") or []) if isinstance(u, dict)]
            names += [str(n) for n in (r.get("names") or [])]
            blob = " ".join(names).lower()
            for council, toks in COUNCILS.items():
                if any(t in blob for t in toks):
                    hits[council].append((corpus, names[0][:90]))

for council in COUNCILS:
    rows = hits.get(council, [])
    print(f"{council}: {len(rows)} rows" + ("" if not rows else f" e.g. {rows[:2]}"))
