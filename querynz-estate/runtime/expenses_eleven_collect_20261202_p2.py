"""estate-small-gaps @ expenses-eleven-workbooks, pass 2: the 11 members'
expense workbooks. Pass 1 (2026-12-02): all 11 given www.parliament.nz
/media/<id>/ URLs read clean HTTP 404 (no WAF challenge) — 11 gap rows
appended. The files live on at the same /media/<id>/ paths on
www3.parliament.nz (the host the site's live pages now link). Pass 2: one
read per URL variant, polite pacing 5 s, no re-hammering; each workbook
landed whole-as-fetched under the originally-listed URL, the serving
address + response metadata recorded.
"""
import sys, os, json, time, urllib.request, urllib.error

os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or "1"
sys.path.insert(0, "/opt/data/querynz-estate/runtime")

from support import db                                    # noqa: E402
from support.docstore.landing import land                 # noqa: E402

GAPS = "/opt/data/querynz-estate/gaps/expenses.jsonl"
OUT = "/opt/data/querynz-estate/gap-audit-2026-11-21/expenses-eleven-workbooks-20261202.json"

IDS = [
    ("6465", "disclosure-of-members-expenses-from-1-january-to-31-march-2020.xlsx"),
    ("6280", "disclosure-of-members-expenses-from-1-october-to-31-december-2019.xlsx"),
    ("4490", "members-expense-disclosure-1-july-to-30-september-2017.xlsx"),
    ("4248", "members-expense-disclosure-1-april-to-30-june-2017.xlsx"),
    ("3089", "members-expense-disclosure-july-september-2016.xlsx"),
    ("2924", "members-expense-disclosure-1-april-to-30-june-2016.xlsx"),
    ("2696", "members-expense-disclosure-1-january-to-31-march-2016-xlsx-24k.xlsx"),
    ("2634", "disclosure-of-members-expenses-1-october-to-31-december-2015-xlsx-24k-2.xlsx"),
    ("1415", "disclosure-of-members-expenses-1-july-to-30-september-2015.xlsx"),
    ("1417", "disclosure-of-members-expenses-1-april-to-30-june-2015.xlsx"),
    ("1222", "disclosure-of-members-expenses-1-january-2015-to-31-march-2015-1.xls"),
]
HOSTS = ["https://www.parliament.nz", "https://www3.parliament.nz"]

conn = db.connect(db.OWNER_KEY, "querynz_v4")


def gap(url, reason, status="open"):
    with open(GAPS, "a") as f:
        f.write(json.dumps({"source": "expenses", "url": url, "reason": reason,
                            "status": status,
                            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")


def read(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "QueryNZIngest/1.0 (estate collection; polite)"},
        method="GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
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


report = {}
landed = failed = 0
for mid, fname in IDS:
    orig = "%s/media/%s/%s" % (HOSTS[0], mid, fname)
    entry = {"original_url": orig, "reads": []}
    workbook = None
    for host in HOSTS:
        url = "%s/media/%s/%s" % (host, mid, fname)
        meta, body = read(url)
        entry["reads"].append(meta)
        served = body[:4] in (b"PK\x03\x04", b"\xd0\xcf\x11\xe0")
        print(("OK " if (meta["http_status"] == 200 and served) else "-- "),
              meta["http_status"], len(body), "served_ok" if served else "not-xls",
              url[-65:], flush=True)
        if meta["http_status"] == 200 and body and (served or not workbook):
            meta["leading_bytes_ok"] = served
            workbook = (url, meta, body)
            break
        time.sleep(5)
    if not workbook or not workbook[2]:
        reason = "no read served the workbook: %s" % ";".join(
            "%s@%s" % (m["http_status"], "www" if i == 0 else "www3")
            for i, m in enumerate(entry["reads"]))
        entry["result"] = "failed"
        failed += 1
        gap(orig, reason[:240])
        print("FAIL", orig[-65:], flush=True)
    else:
        url, meta, body = workbook
        ref, new = land(body, name=orig, source="expenses", conn=conn, name_kind="url",
                        content_type=meta["content_type"])
        entry["result"] = "landed" if new else "already held"
        entry["sha256"] = ref.sha256
        entry["bytes"] = len(body)
        entry["served_url"] = meta["final_url"]
        entry["content_type"] = meta["content_type"]
        entry["content_length_header"] = meta["content_length"]
        entry["last_modified"] = meta["last_modified"]
        entry["etag"] = meta["etag"]
        landed += 1
        print("LANDED", "NEW" if new else "held", fname[:55], len(body), ref.sha256[:12], flush=True)
        gap(orig, "www read 404 (pass 1 gap row); workbook served at %s and landed" % meta["final_url"],
            status="resolved")
    report[orig] = entry
    time.sleep(5)

detail = {"pass": 2, "run_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "landed": landed, "failed": failed, "workbooks": report}
json.dump(detail, open(OUT, "w"), indent=1)
print(f"COLLECT DONE landed={landed} failed={failed}", flush=True)
