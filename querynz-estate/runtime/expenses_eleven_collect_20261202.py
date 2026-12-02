"""estate-small-gaps @ expenses-eleven-workbooks: 11 members' expense
workbooks from parliament.nz, whole-as-fetched (bytes as served + sha256 +
the response's own metadata), landed through the estate land() wrapper.
Polite pacing (5 s between reads). Every failed read appends one gaps row;
no re-hammering inside the run.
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

URLS = [
    "https://www.parliament.nz/media/6465/disclosure-of-members-expenses-from-1-january-to-31-march-2020.xlsx",
    "https://www.parliament.nz/media/6280/disclosure-of-members-expenses-from-1-october-to-31-december-2019.xlsx",
    "https://www.parliament.nz/media/4490/members-expense-disclosure-1-july-to-30-september-2017.xlsx",
    "https://www.parliament.nz/media/4248/members-expense-disclosure-1-april-to-30-june-2017.xlsx",
    "https://www.parliament.nz/media/3089/members-expense-disclosure-july-september-2016.xlsx",
    "https://www.parliament.nz/media/2924/members-expense-disclosure-1-april-to-30-june-2016.xlsx",
    "https://www.parliament.nz/media/2696/members-expense-disclosure-1-january-to-31-march-2016-xlsx-24k.xlsx",
    "https://www.parliament.nz/media/2634/disclosure-of-members-expenses-1-october-to-31-december-2015-xlsx-24k-2.xlsx",
    "https://www.parliament.nz/media/1415/disclosure-of-members-expenses-1-july-to-30-september-2015.xlsx",
    "https://www.parliament.nz/media/1417/disclosure-of-members-expenses-1-april-to-30-june-2015.xlsx",
    "https://www.parliament.nz/media/1222/disclosure-of-members-expenses-1-january-2015-to-31-march-2015-1.xls",
]

conn = db.connect(db.OWNER_KEY, "querynz_v4")


def gap(url, reason):
    with open(GAPS, "a") as f:
        f.write(json.dumps({"source": "expenses", "url": url, "reason": reason,
                            "status": "open",
                            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")


report = {}
for i, url in enumerate(URLS):
    req = urllib.request.Request(url, headers={
        "User-Agent": "QueryNZIngest/1.0 (estate collection; polite)",
        "Accept": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,"
                  "application/vnd.ms-excel,application/octet-stream,*/*;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            meta = {
                "http_status": r.status,
                "content_type": r.headers.get("Content-Type", ""),
                "content_length": r.headers.get("Content-Length", ""),
                "last_modified": r.headers.get("Last-Modified", ""),
                "etag": r.headers.get("ETag", ""),
                "final_url": r.geturl(),
                "bytes_read": len(body),
            }
    except urllib.error.HTTPError as e:
        meta = {"http_status": e.code, "final_url": url}
        body = b""
    except Exception as e:
        meta = {"http_status": 0, "final_url": url, "error": str(e)[:200]}
        body = b""

    if meta.get("http_status") != 200 or not body:
        reason = "HTTP %s" % meta.get("http_status")
        report[url] = {"result": "failed read", **meta}
        gap(url, reason)
        print("X", reason, url[-70:], flush=True)
        time.sleep(5)
        continue

    try:
        ref, new = land(body, name=url, source="expenses", conn=conn, name_kind="url",
                        content_type=meta["content_type"])
    except Exception as exc:
        # the estate's instruction: if land() fails because the store root needs
        # creating, create the source dir and retry this one URL
        if not os.path.isdir("/opt/data/querynz-estate/sources/expenses"):
            os.makedirs("/opt/data/querynz-estate/sources/expenses", exist_ok=True)
            print("created sources/expenses, retrying", flush=True)
            try:
                ref, new = land(body, name=url, source="expenses", conn=conn,
                                name_kind="url", content_type=meta["content_type"])
            except Exception as exc2:
                report[url] = {"result": "failed landing", "detail": f"{type(exc2).__name__}: {str(exc2)[:200]}", **meta}
                gap(url, f"landing failed: {type(exc2).__name__}")
                print("X landing", url[-70:], exc2, flush=True)
                time.sleep(5)
                continue
        else:
            report[url] = {"result": "failed landing", "detail": f"{type(exc).__name__}: {str(exc)[:200]}", **meta}
            gap(url, f"landing failed: {type(exc).__name__}")
            print("X landing", url[-70:], exc, flush=True)
            time.sleep(5)
            continue

    report[url] = {"result": "landed" if new else "already held",
                   "sha256": ref.sha256, **meta}
    print("OK", "NEW" if new else "held", url[-70:], len(body), flush=True)
    time.sleep(5)

json.dump(report, open(OUT, "w"), indent=1)
ok = sum(1 for v in report.values() if v["result"] in ("landed", "already held"))
print(f"COLLECT DONE {ok}/{len(URLS)}", flush=True)
