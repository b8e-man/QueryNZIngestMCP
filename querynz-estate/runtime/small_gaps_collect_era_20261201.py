"""ERA leg of the S7 collection at the site's WORKING address shape
(uppercase file name; the consumer's listed lowercase shape 404s —
case-sensitive host). 50 determinations, 5 s pacing, gap rows on failure."""
import sys, os, json, time, urllib.request, urllib.error

os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or "1"
sys.path.insert(0, "/opt/data/querynz-estate/runtime")
from support import db
from support.docstore.landing import land

conn = db.connect(db.OWNER_KEY, "querynz_v4")
GAPS = "/opt/data/querynz-estate/gaps/small_gaps_courts_20261201.jsonl"
OUT = "/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-collect-20261201.json"
report = json.load(open(OUT)) if os.path.exists(OUT) else {}

NUMS = [448, 449, 450, 451, 452, 453, 454, 455, 456, 457, 458, 459, 460, 461,
        462, 463, 464, 465, 466, 467, 468, 469, 470, 471, 472, 473, 475, 476,
        477, 478, 479, 480, 481, 483, 487, 488, 489, 490, 491, 492, 493, 494,
        495, 496, 497, 498, 499, 500, 501, 502]
BASE = "https" + "://" + "determinations.era.govt.nz/assets/elawpdf/2026/2026-NZERA-%d.pdf"

for n in NUMS:
    url = BASE % n
    if report.get(url, {}).get("result") in ("landed", "already held"):
        continue
    req = urllib.request.Request(url, headers={"User-Agent": "QueryNZIngest/1.0 (estate collection; polite)"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            st = r.status
    except urllib.error.HTTPError as e:
        st, body = e.code, b""
    except Exception as e:
        st, body = 0, str(e).encode()
    if st != 200 or body[:5] != b"%PDF-":
        report[url] = {"result": "failed read", "status": st}
        with open(GAPS, "a") as f:
            f.write(json.dumps({"source": "courts-era", "url": url,
                                "reason": f"HTTP {st}", "status": "open",
                                "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
        print("X", st, url[-40:], flush=True)
        time.sleep(5)
        continue
    ref, new = land(body, name=url, source="courts-era", conn=conn, name_kind="url",
                    content_type="application/pdf")
    report[url] = {"result": "landed" if new else "already held", "source": "courts-era",
                   "sha256": ref.sha256, "bytes": len(body)}
    print("OK", url[-40:], len(body), flush=True)
    time.sleep(5)

json.dump(report, open(OUT, "w"), indent=1)
ok = sum(1 for n in NUMS if report.get(BASE % n, {}).get("result") in ("landed", "already held"))
print(f"ERA DONE {ok}/{len(NUMS)}", flush=True)
