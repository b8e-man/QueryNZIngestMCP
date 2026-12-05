"""estate-small-gaps @ court-and-era-addresses / courts-judgments: the 12 named
judgments (10 unique documents). All 10 resolved to the courts' CURRENT
addresses (verified serving 2026-12-03):
  - 7 courtsofnz /assets/cases/2026/ files (uppercase variants — the paired
    uppercase addresses that 404ed 2026-12-01 serve 200 again)
  - [2024] NZEnvC 320 at environmentcourt.govt.nz (case page link, Decisions/)
  - [2025] NZHC 3892/3958 still 404 both variants on courtsofnz; resolved to
    the JDO document addresses the court-scraper's /jdo-search-api query
    returns (exact-citation matches, fetched 200 by the scraper 2026-11-02).
One read per resolved address, polite pacing 5 s, whole-as-fetched landing.
"""
import sys, os, json, time, urllib.request, urllib.error, hashlib

os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or "1"
sys.path.insert(0, "/opt/data/querynz-estate/runtime")

from support import db                                    # noqa: E402
from support.docstore.landing import land                 # noqa: E402

GAPS = "/opt/data/querynz-estate/gaps/small_gaps_courts_20261201.jsonl"
OUT = "/opt/data/querynz-estate/gap-audit-2026-11-21/courts-resolver-12-20261205.json"

DOCS = [
    # (citation, resolved url, old gap-row url)
    ("[2026] NZHC 3425", "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-NZHC-3425.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-nzhc-3425.pdf"),
    ("[2026] NZHC 3426", "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-NZHC-3426.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-nzhc-3426.pdf"),
    ("[2026] NZHC 3558", "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-NZHC-3558.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-nzhc-3558.pdf"),
    ("[2026] NZHC 3597", "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-NZHC-3597.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-nzhc-3597.pdf"),
    ("[2026] NZSC 171", "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-NZSC-171.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-nzsc-171.pdf"),
    ("[2026] NZSC 177", "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-NZSC-177.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-nzsc-177.pdf"),
    ("[2026] NZSC 178", "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-NZSC-178.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2026/2026-nzsc-178.pdf"),
    ("[2025] NZHC 3892", "https://www.justice.govt.nz/jdo_documents/workspace___SpacesStore_e7f48f51_1eea_4830_b74a_171d6b5c2f42.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2025/2025-nzhc-3892.pdf"),
    ("[2025] NZHC 3958", "https://www.justice.govt.nz/jdo_documents/workspace___SpacesStore_1ca306d1_e4d2_459b_87e1_69a21a1cf170.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2025/2025-nzhc-3958.pdf"),
    ("[2024] NZEnvC 320", "https://www.environmentcourt.govt.nz/assets/Documents/Decisions/2024-NZEnvC-320-New-Zealand-Transport-Agency-Waka-Kotahi.pdf",
     "https://www.courtsofnz.govt.nz/assets/cases/2024/2024-nzenvc-320.pdf"),
]

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0 (Query NZ corpus capture; contact arthur@betelgeuse.co.nz)"

conn = db.connect(db.OWNER_KEY, "querynz_v4")


def read(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            body = r.read()
            return {"http_status": r.status,
                    "content_type": r.headers.get("Content-Type", ""),
                    "content_length": r.headers.get("Content-Length", ""),
                    "last_modified": r.headers.get("Last-Modified", ""),
                    "etag": r.headers.get("ETag", ""),
                    "final_url": r.geturl(),
                    "bytes_read": len(body)}, body
    except urllib.error.HTTPError as e:
        return {"http_status": e.code, "final_url": url,
                "content_type": e.headers.get("Content-Type", "") if e.headers else ""}, b""
    except Exception as e:
        return {"http_status": 0, "final_url": url, "error": str(e)[:200], "content_type": ""}, b""


def gaprow(url, reason, status="open"):
    with open(GAPS, "a") as f:
        f.write(json.dumps({"source": "courts-collection", "url": url, "reason": reason,
                            "status": status,
                            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")


report = {}
landed = failed = 0
for cite, url, old in DOCS:
    meta, body = read(url)
    pdf_ok = body[:4] == b"%PDF"
    entry = {"citation": cite, "resolved_url": url, "old_gap_url": old, "reads": [meta]}
    if meta["http_status"] == 200 and body and pdf_ok:
        ref, new = land(body, name=url, source="courts", conn=conn, name_kind="url",
                        content_type="application/pdf")
        entry["result"] = "landed" if new else "already held"
        entry["sha256"] = ref.sha256
        entry["bytes"] = len(body)
        entry["content_type"] = meta["content_type"]
        entry["content_length_header"] = meta["content_length"]
        entry["last_modified"] = meta["last_modified"]
        entry["etag"] = meta["etag"]
        landed += 1
        gaprow(old, "HTTP 404 (2026-12-01); resolved to the courts' current address %s and landed whole-as-fetched" % url,
               status="resolved")
        print("LANDED", "NEW" if new else "held", cite, len(body), ref.sha256[:12], flush=True)
    else:
        entry["result"] = "failed"
        entry["leading_bytes_ok"] = pdf_ok
        failed += 1
        reason = "resolved-address read failed: %s" % ";".join(
            "%s %s" % (meta["http_status"], meta.get("error") or "")[:120])
        gaprow(old, reason, status="open")
        print("FAIL", cite, meta["http_status"], len(body), flush=True)
    report[cite] = entry
    time.sleep(5)

detail = {"pass": "courts-resolver-12", "run_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "landed": landed, "failed": failed, "documents": report}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(detail, open(OUT, "w"), indent=1)
print("COLLECT DONE landed=%d failed=%d" % (landed, failed), flush=True)
