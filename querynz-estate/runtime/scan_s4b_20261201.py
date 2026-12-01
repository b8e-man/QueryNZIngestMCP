import json

def show(path, tokens, label):
    print("==", label)
    n = 0
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            names = [str(r.get("url") or ""), str(r.get("name") or "")]
            names += [str(u.get("url") or "") for u in (r.get("urls") or []) if isinstance(u, dict)]
            names += [str(x) for x in (r.get("names") or [])]
            blob = " ".join(names).lower()
            if any(t in blob for t in tokens):
                addrs = [x for x in names if "://" in x]
                print("  ", (addrs or names)[:2])
                n += 1
                if n >= 5:
                    return

show("/opt/data/querynz-estate/sources/local_elections/manifest.jsonl",
     ["ecan", "environmentcanterbury", "environment canterbury"], "ECAN (local_elections)")
show("/opt/data/querynz-estate/sources/candidate_returns/manifest.jsonl",
     ["southland"], "Southland (candidate_returns)")
