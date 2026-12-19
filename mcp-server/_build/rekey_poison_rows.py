"""Re-key today's poison fetch rows to their order_id so `pending` excludes them,
and gap-ledger each one. Idempotent: INSERT OR REPLACE on (item, stage).
"""
import datetime as dt
import json
import sqlite3

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
GAPS = "/opt/data/querynz-estate/gaps/tenancy_orders.jsonl"
now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

c = sqlite3.connect(DB)
c.execute("pragma busy_timeout = 10000")

before = c.execute("select count(*) from orders where document is null").fetchone()[0]

urls = [r[0] for r in c.execute(
    "select distinct item from set_aside where stage='fetch' "
    "and item like '%Documents%' and at >= '2026-12-18' order by item")]

why = ("source resets the connection on this address (asked 2026-12-17/18, "
       "3 attempts; other documents on the same host read whole HTTP 200 "
       "application/pdf at the same minute) - failed read, not retried")

done = []
with open(GAPS, "a", encoding="utf-8") as g:
    for u in urls:
        r = c.execute("select order_id, published_date from orders where source_url=?",
                      (u,)).fetchone()
        if not r:
            print("NO ORDER ROW", u.rsplit("/", 1)[-1])
            continue
        oid = r[0]
        c.execute("insert or replace into set_aside (item, stage, reason, at) values (?,?,?,?)",
                  (str(oid), "fetch", why, now))
        g.write(json.dumps({"source": "tenancy_tribunal", "url": u,
                            "reason": "transport-reset-at-source", "status": "failed",
                            "at": now, "order_id": str(oid),
                            "note": why}) + "\n")
        done.append((oid, str(r[1])))

c.commit()
after = c.execute("select count(*) from orders where document is null").fetchone()[0]
sa = c.execute("select count(*) from set_aside where stage='fetch'").fetchone()[0]
print(json.dumps({"rekeyed": done, "pending_before": before,
                  "pending_after": after, "set_aside_fetch_rows": sa}))
c.close()
