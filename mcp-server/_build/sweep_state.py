import json, os, glob
E = "/opt/data/querynz-estate"
# fma + worksafe manifests: how many records, which urls, any of the 17/5 asked pages present?
ask_fma = [
"andrew-robinson-and-mark-turnock","apple-fields-limited","archer-and-hil","arena-capitalblackfort","craigs","david-ross","eoin-malcolm-miller-johnson","eroad",
"investigation-of-potential-disclosure-breaches-during-the-failure-of-wynyard-group-limited","milford-asset-management-limited-settlement-agreement",
"morgan-devere-n-rene-moorby","mr-patterson","mr-talbot","pcc-decision","south-and-provan","syndicated-trusts-limited-stop-order","viaduct-capital-and-mutual-finance-case"]
for corp in ["fma","worksafe"]:
    m = os.path.join(E, "sources", corp, "manifest.jsonl")
    rows = []
    if os.path.exists(m):
        with open(m) as f:
            for line in f:
                line=line.strip()
                if line:
                    try: rows.append(json.loads(line))
                    except: pass
    print(corp, "manifest rows:", len(rows))
    if rows:
        print(" keys:", list(rows[0].keys()))
        urls = [r.get("url","") or r.get("source_url","") for r in rows]
        hits = [u for u in urls if any(a in u for a in ask_fma)]
        print(" asked-pages hits:", len(hits))
        outcomes = {}
        for r in rows:
            o = r.get("outcome", r.get("status","?"))
            outcomes[o] = outcomes.get(o,0)+1
        print(" outcomes:", outcomes)
        print(" sample row:", json.dumps(rows[0])[:300])
# check records.jsonl existence
for corp in ["fma","worksafe"]:
    rj = os.path.join(E, "sources", corp, "records.jsonl")
    print(corp, "records.jsonl exists:", os.path.exists(rj), os.path.getsize(rj) if os.path.exists(rj) else 0)
# any linz/overseas corpus anywhere?
print(" overseas dirs:", [d for d in glob.glob(E+"/sources/*") if "overseas" in d.lower() or "linz" in d.lower() or "oio" in d.lower()])
