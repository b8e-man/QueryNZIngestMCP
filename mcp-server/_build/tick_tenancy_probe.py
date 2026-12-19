#!/usr/bin/env python3
"""Read-only leg-2g viability probe for the tenancy lane (no writes)."""
import sqlite3, os

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
conn = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
c = conn.cursor()

tables = [r[0] for r in c.execute("select name from sqlite_master where type='table'")]
print("tables:", tables)

cols = [r[1] for r in c.execute("pragma table_info(orders)")]
print("orders cols:", cols)

print("total / held:", c.execute("select count(*), count(document) from orders").fetchone())

print("pending by month (month, enumerated, held):")
for r in c.execute("select substr(published_date,1,7), count(*), count(document) from orders "
                   "where document is null group by 1 order by 1"):
    print("  ", r)

print("pending total:", c.execute("select count(*) from orders where document is null").fetchone()[0])

print("last-pass span (count, min, max) since 2026-12-17 21:00:")
print("  ", c.execute("select count(*), min(captured_at), max(captured_at) from orders "
                      "where captured_at >= '2026-12-17 21:00'").fetchone())

print("newest captured_at overall:", c.execute("select max(captured_at) from orders").fetchone())

print("set_aside by stage:", c.execute("select stage, count(*) from set_aside group by stage").fetchall())
conn.close()
