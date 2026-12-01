"""estate-small-gaps S2+S7 collection: 59 named addresses (9 courtsofnz +
50 ERA + the EnvC citation resolved to the court's asset shape) plus the 2
S2 judgments not held anywhere. Whole-as-fetched into the courts collection
(sources/courts / sources/courts-era), polite pacing, gap rows on every
failed read. Reads the match JSON + ask bodies for the address lists.
"""
import sys, os, json, time, urllib.request, urllib.error, hashlib

os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from support import db                                    # noqa: E402
from support.docstore.landing import land                 # noqa: E402

conn = db.connect(db.OWNER_KEY, "querynz_v4")
GAPS = "/opt/data/querynz-estate/gaps/small_gaps_courts_20261201.jsonl"
OUT = "/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-collect-20261201.json"

# via strings mirrored from each collection's own rows
def via_for(source):
    try:
        with open(f"/opt/data/querynz-estate/sources/{source}/manifest.jsonl") as f:
            for line in f:
                r = json.loads(line)
                for u in (r.get("urls") or []):
                    if isinstance(u, dict) and u.get("via"):
                        return u["via"]
    except Exception:
        pass
    return ["courts.capture"]

VIA = {"courts": via_for("courts"), "courts-era": via_for("courts-era")}

def gap(url, reason):
    with open(GAPS, "a") as f:
        f.write(json.dumps({"source": "courts-collection", "url": url,
                            "reason": reason, "status": "open",
                            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")

# ── address lists from the ask bodies ────────────────────────────────────────
BODY_30 = "/opt/data/qnz-mcp/channel/bodies/18076eb799b73022fbd3362b36f595c7e04e6ceadb63789ea3b6012b351b71f5"
BODY_30B = "/opt/data/qnz-mcp/channel/bodies/22d9efdca5416041f200f378b68ea2f10cb9cb2145f5384fd9d21936f623f77e"
b30 = json.load(open(BODY_30))
b30b = json.load(open(BODY_30B))
s7 = next(s for s in b30b["sections"] if s["section"] == "court-and-era-addresses")

targets = []  # (source, url)
for host_key, items in s7["addresses"].items():
    if host_key.startswith("courtsofnz"):
        base = "https" + "://" + "www.courtsofnz.govt.nz/assets/cases/"
        for it in items:
            targets.append(("courts", base + it))
    elif host_key.startswith("determinations"):
        for n in items:
            targets.append(("courts-era",
                            "https://determinations.era.govt.nz/assets/elawpdf/2026/2026-nzera-%d.pdf" % n))
    else:
        # "2024 NZEnvC 320" -> the court's asset shape
        y, c, n = items[0].split()
        targets.append(("courts", "https://www.courtsofnz.govt.nz/assets/cases/%s/%s-%s-%s.pdf"
                        % (y, y, c.lower(), n)))
# S2's two not-held judgments (same courtsofnz shape)
for num in (3892, 3958):
    targets.append(("courts", "https://www.courtsofnz.govt.nz/assets/cases/2025/2025-nzhc-%d.pdf" % num))

print("targets:", len(targets), flush=True)
report = {}
for source, url in targets:
    req = urllib.request.Request(url, headers={"User-Agent": "QueryNZIngest/1.0 (estate collection; polite)"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            st = r.status
    except urllib.error.HTTPError as e:
        st = e.code
        body = b""
    except Exception as e:
        st = 0
        body = str(e).encode()
    if st != 200 or body[:5] != b"%PDF-":
        report[url] = {"result": "failed read", "status": st}
        gap(url, f"HTTP {st}")
        print("X", st, url[-60:], flush=True)
        time.sleep(5)
        continue
    ref, new = land(body, name=url, source=source, conn=conn, name_kind="url",
                    content_type="application/pdf")
    report[url] = {"result": "landed" if new else "already held",
                   "source": source, "sha256": ref.sha256, "bytes": len(body)}
    print("OK", source, url[-60:], len(body), flush=True)
    time.sleep(5)

json.dump(report, open(OUT, "w"), indent=1)
ok = sum(1 for v in report.values() if v["result"] in ("landed", "already held"))
print(f"COLLECT DONE {ok}/{len(targets)}", flush=True)
