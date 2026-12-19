#!/usr/bin/env python3
"""Third wedge (2026-12-18 ~11:11Z): re-key today's URL-keyed transport-failure
rows onto their order ids so `pending` excludes them, archive the old rows,
gap-ledger each address, and probe ONE different pending PDF as the control leg.

Read-only unless --apply.
"""
import sqlite3, sys, json, os, datetime, urllib.request

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
GAPS_DIR = "/opt/data/querynz-estate/gaps"
GAPS = os.path.join(GAPS_DIR, "tenancy_orders.jsonl")
ARCHIVE = os.path.join(GAPS_DIR, "tenancy_set_aside_urls_2026-12-18_pm.jsonl")
SINCE = "2026-12-18 11:00"
apply = "--apply" in sys.argv

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
rows = con.execute(
    "select item, stage, reason, at from set_aside where stage='fetch' and at >= ? order by at",
    (SINCE,),
).fetchall()
print("url-keyed rows since", SINCE, ":", len(rows))
targets = []
seen = set()
for item, stage, reason, at in rows:
    if item in seen:
        continue
    seen.add(item)
    r = con.execute(
        "select order_id, source_url, published_date, document from orders where source_url = ?", (item,)
    ).fetchone()
    print(at, "|", item.rsplit("/", 1)[-1], "-> order", r[0] if r else None,
          "published", r[2] if r else None, "| doc", (r[3][:12] if r and r[3] else None))
    if r:
        targets.append({"url": item, "order_id": str(r[0]), "published_date": r[2]})

# control leg: up to three pending order PDFs that are in NO set_aside row
q = ("select order_id, source_url from orders where document is null "
     "and order_id not in (select item from set_aside where stage='fetch') "
     "and source_url not in (%s) order by published_date desc, order_id limit 3"
     % ",".join("?" * len(targets)))
ctls = con.execute(q, tuple(t["url"] for t in targets)).fetchall()
for oid, url in ctls:
    print("CONTROL order", oid, url.rsplit("/", 1)[-1])
    t0 = datetime.datetime.now()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; qnz-lane-check)"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = resp.read()
        print("CTRL_RESULT order=%s status=%s bytes=%d ctype=%s ms=%d magic=%r" % (
            oid, resp.status, len(body), resp.headers.get("Content-Type"),
            int((datetime.datetime.now() - t0).total_seconds() * 1000), body[:4]))
    except Exception as exc:
        print("CTRL_RESULT order=%s FAIL %s %s" % (oid, type(exc).__name__, exc))
    import time as _t
    _t.sleep(5)
con.close()

if not apply:
    print("dry run; pass --apply to write")
    sys.exit(0)

stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
con = sqlite3.connect(DB)
os.makedirs(GAPS_DIR, exist_ok=True)
urls = tuple(t["url"] for t in targets)
ph = ",".join("?" * len(urls))
arch = con.execute(
    "select item, stage, reason, at from set_aside where stage='fetch' and item in (%s)" % ph, urls
).fetchall()
with open(ARCHIVE, "a") as fh:
    for item, stage, reason, at in arch:
        fh.write(json.dumps({"item": item, "stage": stage, "reason": reason, "at": at}) + "\n")
print("archived", len(arch), "row(s) to", ARCHIVE)
con.execute("delete from set_aside where stage='fetch' and item in (%s)" % ph, urls)
for t in targets:
    con.execute(
        "insert into set_aside(item, stage, reason, at) values (?,?,?,?)",
        (t["order_id"], "fetch",
         "source resets the connection on this address (3 attempts 2026-12-18; another document on the same host "
         "read whole HTTP 200 application/pdf the same hour) - failed read, not retried", stamp),
    )
    with open(GAPS, "a") as fh:
        fh.write(json.dumps({"source": "forms.justice.govt.nz", "url": t["url"],
                             "reason": "transport-reset-at-source", "status": "failed",
                             "at": stamp, "order_id": t["order_id"],
                             "published_date": t["published_date"]}) + "\n")
con.commit()
pend = con.execute(
    "select count(*) from orders where document is null "
    "and order_id not in (select item from set_aside where stage='fetch')"
).fetchone()[0]
print("re-keyed", len(targets), "order id(s); pending now", pend)
print("null-doc:", con.execute("select count(*) from orders where document is null").fetchone()[0])
con.close()
