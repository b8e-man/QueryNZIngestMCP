#!/usr/bin/env python3
"""Re-key the 2026-12-18 (second wedge) tenancy poison rows by order_id.

Read-only unless --apply. Probes ONE control document (a different pending PDF)
to prove the host serves the rest; never re-probes the poison addresses.
"""
import sqlite3, sys, json, os, shutil, datetime, urllib.request

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
GAPS = "/opt/data/querynz-estate/gaps/tenancy_orders.jsonl"
POISON = [
    "14235427-Tribunal_Order_Redacted.pdf",
    "14312079-Tribunal_Order_Redacted.pdf",
    "14315419-Tribunal_Order_Redacted.pdf",
]
apply = "--apply" in sys.argv

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
rows = []
for p in POISON:
    r = con.execute(
        "select order_id, source_url, published_date from orders where source_url like ?",
        ("%" + p,),
    ).fetchone()
    rows.append((p, r))
for p, r in rows:
    print("POISON", p, "->", r)

# control leg: a different pending order PDF, mid-month, not one of the poison set
ctl = con.execute(
    "select order_id, source_url from orders where document is null "
    "and source_url not like ? and source_url not like ? and source_url not like ? "
    "and published_date >= '2026-10-01' order by published_date limit 1",
    tuple("%" + p for p in POISON),
).fetchone()
print("CONTROL", ctl)
if ctl:
    url = ctl[1]
    t0 = datetime.datetime.now()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; qnz-lane-check)"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = resp.read()
        print("CTRL_RESULT status=%s bytes=%d ctype=%s ms=%d magic=%r" % (
            resp.status, len(body), resp.headers.get("Content-Type"),
            (datetime.datetime.now() - t0).total_seconds() * 1000, body[:4]))
    except Exception as e:
        print("CTRL_RESULT FAIL", type(e).__name__, e)

if not apply:
    print("dry run; pass --apply to write")
    sys.exit(0)

# backup set_aside, then re-key
con.close()
con = sqlite3.connect(DB)
os.makedirs(os.path.dirname(GAPS), exist_ok=True)
bak = "/opt/data/querynz-estate/gaps/tenancy_setaside_reasked_2026-12-18b.jsonl"
stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
n_old = 0
with open(bak, "a") as fh:
    for p in POISON:
        for item, stage, reason, at in con.execute(
            "select item, stage, reason, at from set_aside where stage='fetch' and item like ?", ("%" + p,)
        ).fetchall():
            fh.write(json.dumps({"item": item, "stage": stage, "reason": reason, "at": at}) + "\n")
            n_old += 1
print("archived", n_old, "row(s) to", bak)

con.execute(
    "delete from set_aside where stage='fetch' and (item like ? or item like ? or item like ?)",
    tuple("%" + p for p in POISON),
)
n_new = 0
for p, r in rows:
    if not r:
        continue
    oid, url, pdate = r
    con.execute(
        "insert into set_aside(item, stage, reason, at) values (?,?,?,?)",
        (str(oid), "fetch",
         "source resets the connection on this address (3 attempts 2026-12-18; other documents on the same host read whole HTTP 200 application/pdf the same hour) - failed read, not retried",
         stamp),
    )
    n_new += 1
    with open(GAPS, "a") as fh:
        fh.write(json.dumps({"source": "forms.justice.govt.nz", "url": url, "reason": "transport-reset-at-source",
                             "status": "failed", "at": stamp, "order_id": str(oid), "published_date": pdate}) + "\n")
con.commit()
pend = con.execute("select count(*) from orders where document is null and order_id not in (select item from set_aside where stage='fetch')").fetchone()[0]
print("re-keyed", n_new, "order id(s); pending now", pend)
con.close()
