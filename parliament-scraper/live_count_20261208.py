#!/usr/bin/env python3
"""One-shot live count probe for sc-evidence (preset 11) and sc-reports (preset 14),
mirroring build_parliament_resume_20261206.py's shape. Single sequential requests,
5 s floor between them. Writes JSON to data/live_count_20261208.json."""
import json
import time
import urllib.request

BASE = "https" + "://" + "bills" + "." + "parliament" + "." + "nz" + "/api/data/search"
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
SHAPE = {
    "id": None, "documentPreset": 1, "keyword": None, "selectCommittee": None,
    "status": [], "documentTypes": [], "documentSubtypes": [], "beforeCommittee": None,
    "billStages": [], "billTab": None, "billId": None, "includeBillStages": True,
    "subject": None, "person": None, "parliament": None, "dateFrom": None,
    "dateTo": None, "datePeriod": None, "restrictedFrom": None, "restrictedTo": None,
    "terminatedReason": None, "sortBy": None, "sortDirection": None,
}

def post(body):
    req = urllib.request.Request(
        BASE, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())

out = {}
for name, preset in (("sc-evidence", 11), ("sc-reports", 14)):
    body = dict(SHAPE, documentPreset=preset, pageSize=1, page=1)
    try:
        resp = post(body)
        out[name] = {
            "totalResults": resp.get("totalResults"),
            "rows_on_page": len(resp.get("results") or []),
        }
    except Exception as e:
        out[name] = {"error": repr(e)}
    time.sleep(5)

with open("/opt/data/parliament-scraper/data/live_count_20261208.json", "w") as f:
    json.dump(out, f, indent=1)
print(json.dumps(out))
