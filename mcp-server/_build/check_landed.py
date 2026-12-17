import json
asked = ["andrew-robinson-and-mark-turnock","apple-fields-limited","archer-and-hil","arena-capitalblackfort","craigs","david-ross","eoin-malcolm-miller-johnson","eroad","investigation-of-potential-disclosure-breaches-during-the-failure-of-wynyard-group-limited","milford-asset-management-limited-settlement-agreement","morgan-devere-n-rene-moorby","mr-patterson","mr-talbot","pcc-decision","south-and-provan","syndicated-trusts-limited-stop-order","viaduct-capital-and-mutual-finance-case"]
hits = set()
for corp, pats in [("fma", asked),]:
    with open(f"/opt/data/querynz-estate/sources/{corp}/manifest.jsonl") as f:
        for line in f:
            line=line.strip()
            if not line: continue
            try: r=json.loads(line)
            except: continue
            for u in r.get("urls", []):
                url = u.get("url","")
                for a in pats:
                    if a in url:
                        hits.add(a)
print("fma manifest rows with asked case pages:", len(hits))
print("landed:", sorted(hits))
ws = ["airtech-limited","directionz-ltd","metropolitan-waste-waikato-limited","nz-hot-house-group-limited-nzhh","rcf-trading-limited"]
hits2=set()
with open("/opt/data/querynz-estate/sources/worksafe/manifest.jsonl") as f:
    for line in f:
        line=line.strip()
        if not line: continue
        try: r=json.loads(line)
        except: continue
        for u in r.get("urls", []):
            url=u.get("url","")
            for a in ws:
                if a in url: hits2.add(a)
print("worksafe manifest rows with asked pages:", len(hits2))
print("landed:", sorted(hits2))
import os
p="/opt/data/querynz-estate/sources/overseas-investment/manifest.jsonl"
p2="/opt/data/querynz-estate/sources/overseas_investment/manifest.jsonl"
print("overseas manifest exists:", os.path.exists(p), os.path.exists(p2))
