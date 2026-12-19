#!/usr/bin/env python3
"""Read-only: list the newest tenancy set_aside rows (third wedge, ~11:11Z) and map them to orders."""
import sqlite3

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
print("== set_aside (stage=fetch) newest first ==")
for item, stage, reason, at in con.execute(
    "select item, stage, reason, at from set_aside where stage='fetch' order by at desc limit 30"
):
    print(at, "|", item, "|", reason[:90])
print("\n== newest rows only (at >= '2026-12-18T10:50') ==")
new = con.execute(
    "select item, stage, reason, at from set_aside where stage='fetch' and at >= '2026-12-18T10:50' order by at"
).fetchall()
for item, stage, reason, at in new:
    r = None
    if item.startswith("http"):
        r = con.execute("select order_id, source_url, published_date from orders where source_url=?", (item,)).fetchone()
    else:
        r = con.execute("select order_id, source_url, published_date from orders where order_id=?", (item,)).fetchone()
    print(at, "|", item, "->", r)
print("\nnew_rows:", len(new))
print("pending:", con.execute("select count(*) from orders where document is null and order_id not in (select item from set_aside where stage='fetch')").fetchone()[0])
print("held:", con.execute("select count(document) from orders").fetchone()[0], "total:", con.execute("select count(*) from orders").fetchone()[0])
con.close()
