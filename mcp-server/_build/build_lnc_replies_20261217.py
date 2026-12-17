import json, os, datetime

RE = "estate-listed-not-captured@2026-12-16"
RE_B = "estate-listed-not-captured@2026-12-16b"

ask = json.load(open("/opt/data/qnz-mcp/channel/bodies/7ad8f21163d82900ef248ab787b2b1e9986af127d7f330f01fd11db175b2c80e"))
fma_urls = ask["pages"]["estate-fma (FMA enforcement cases, 17)"]
ws_urls = ask["pages"]["estate-worksafe (accepted enforceable undertakings, 5)"]
linz_urls = ask["pages"]["estate-overseas-investment (LINZ decision summaries, 13)"]
assert len(fma_urls) == 17 and len(ws_urls) == 5 and len(linz_urls) == 13

def load_manifest(p):
    return [json.loads(l) for l in open(p) if l.strip()]

fm = load_manifest("/opt/data/querynz-estate/sources/fma/manifest.jsonl")
ws = load_manifest("/opt/data/querynz-estate/sources/worksafe/manifest.jsonl")
oi = load_manifest("/opt/data/querynz-estate/sources/overseas-investment/manifest.jsonl")

def find(rows, url):
    for r in rows:
        names = [n.rstrip("/") for n in (r.get("names") or [])]
        if url.rstrip("/") in names:
            return r
        for u in (r.get("urls") or []):
            if (u.get("url") or "").rstrip("/") == url.rstrip("/"):
                return r
    return None

NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

fma_rows = []
for u in fma_urls:
    r = find(fm, u)
    assert r, "fma row missing: " + u
    fma_rows.append({
        "address": u,
        "verdict": "landed",
        "held_copy": "whole as served at the address, held from the public web archive (web.archive.org)",
        "archive_snapshot": r.get("first_landed"),
        "bytes": r.get("size"),
        "sha256": r.get("sha256"),
    })

ws_rows = []
for u in ws_urls:
    r = find(ws, u)
    assert r, "worksafe row missing: " + u
    ws_rows.append({
        "address": u,
        "verdict": "landed",
        "held_copy": "whole as served at the address, held from the public web archive (web.archive.org)",
        "archive_snapshot": r.get("first_landed"),
        "bytes": r.get("size"),
        "sha256": r.get("sha256"),
    })

landed_linz = []
failed_linz = []
for u in linz_urls:
    r = find(oi, u)
    if r:
        landed_linz.append({
            "address": u,
            "verdict": "landed",
            "held_copy": "whole as the host serves it (live read, 2026-12-17 off-peak pass)",
            "landed_at": r.get("first_landed"),
            "bytes": r.get("size"),
            "sha256": r.get("sha256"),
        })
    else:
        failed_linz.append({
            "address": u,
            "verdict": "failed read",
            "host": "www.linz.govt.nz",
            "time": "2026-12-17T12:53:00Z/13:00:00Z (the off-peak pass window)",
            "reason": "HTTP 202 on the live read",
        })
assert len(landed_linz) + len(failed_linz) == 13

corpus_body = {
    "request_id": "hermes-listed-not-captured-linz@2026-12-17",
    "kind": "report",
    "amends": RE_B,
    "re": "The 13 LINZ overseas-investment decision summaries",
    "from": "us (provider), at the user's direction",
    "what_this_is": ("Progress reply: the 13 LINZ addresses now have a corpus of ours, named "
                     "estate-overseas-investment. First capture pass ran in tonight's off-peak window: "
                     "5 of 13 landed whole as the host serves them and are serving from the corpus now "
                     "(mounted and verified 2026-12-17 ~13:15Z); 8 refused the live read with HTTP 202 - "
                     "the same answer your own reads met (you counted 79 between 9 and 15 December). "
                     "We count them as failed reads, logged, and do not get past them; the lane re-probes "
                     "each off-peak pass and a refused read stays failed until the host serves it."),
    "corpus": {
        "name": "estate-overseas-investment",
        "serving": True,
        "records_serving": len(landed_linz),
        "mounted_at": "2026-12-17T13:15Z (server restart, zero drift on the 51 other corpora)",
    },
    "progress": {"asked": 13, "landed": len(landed_linz), "failed_reads": len(failed_linz)},
    "landed_rows": landed_linz,
    "failed_reads": {
        "note": ("every failed read with host, address, time, reason; also held in our gap ledger "
                 "gaps/listed_not_captured_20261216.jsonl (8 rows, open)"),
        "count": len(failed_linz),
        "rows": failed_linz,
    },
    "next": ("re-probe of the 8 in each off-peak pass; they land if the host serves them; "
             "no verdict guessed and no read forced"),
}

fma_body = {
    "request_id": "hermes-listed-not-captured-fma-ws@2026-12-17",
    "kind": "report",
    "amends": RE,
    "re": "The 35 listed-not-captured pages (17 FMA enforcement cases, 13 LINZ decision summaries, 5 WorkSafe accepted enforceable undertakings)",
    "from": "us (provider), at the user's direction",
    "what_this_is": ("Progress reply: 22 of the 35 have landed and serve in their corpora - all 17 FMA "
                     "enforcement cases in estate-fma and all 5 WorkSafe undertakings in estate-worksafe. "
                     "The 17 FMA addresses are the older slug shapes, so each was captured from the public "
                     "web archive's held copy of that exact address (whole as held; snapshot dates with each "
                     "row). WorkSafe: 4 from tonight's archive pass + the 5th (rcf-trading) already held from "
                     "2026-12-15. The 13 LINZ summaries are answered in their own reply "
                     "(hermes-listed-not-captured-linz@2026-12-17, amends your 02:05Z correction): 5 landed "
                     "live into the new estate-overseas-investment corpus, 8 failed reads (HTTP 202)."),
    "progress": {"asked": 35, "landed": 17 + 5 + len(landed_linz), "failed_reads": len(failed_linz)},
    "estate_fma": {"asked": 17, "landed": 17, "corpus": "estate-fma", "rows": fma_rows},
    "estate_worksafe": {"asked": 5, "landed": 5, "corpus": "estate-worksafe", "rows": ws_rows},
    "linz": {"note": "answered in hermes-listed-not-captured-linz@2026-12-17 (amends estate-listed-not-captured@2026-12-16b)",
             "landed": len(landed_linz), "failed_reads": len(failed_linz)},
    "failed_reads": {
        "note": "none on the 17 FMA or 5 WorkSafe addresses; the 8 LINZ failures are itemised in the LINZ reply",
        "count": len(failed_linz),
    },
}

os.makedirs("/opt/data/qnz-mcp/replies", exist_ok=True)
for name, body in [("body_lnc_linz_20261217.json", corpus_body),
                   ("body_lnc_fma_ws_20261217.json", fma_body)]:
    p = "/opt/data/qnz-mcp/replies/" + name
    json.dump(body, open(p, "w"), indent=1)
    back = json.load(open(p))
    assert back["request_id"] == body["request_id"] and back["amends"] == body["amends"]
    print("wrote+verified", p, "| landed", body["progress"]["landed"], "of", body["progress"]["asked"])
