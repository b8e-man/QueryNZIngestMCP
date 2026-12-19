#!/usr/bin/env python3
"""Read-only: exact per-pass landing counts for the tenancy lane today."""
import sqlite3

DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
print("per-hour captured_at histogram today:")
for h, n in con.execute(
    "select substr(captured_at,1,13), count(*) from orders where captured_at >= '2026-12-18 00:00' "
    "group by 1 order by 1"
):
    print(" ", h, n)
print("\n10:37:46 -> 11:11:01 window:",
      con.execute("select count(*) from orders where captured_at >= '2026-12-18 10:37:46' "
                  "and captured_at <= '2026-12-18 11:11:01'").fetchone()[0])
print("11:13:46 -> now:",
      con.execute("select count(*) from orders where captured_at >= '2026-12-18 11:13:46'").fetchone()[0])
print("held:", con.execute("select count(document) from orders").fetchone()[0],
      "pending:", con.execute("select count(*) from orders where document is null and order_id not in "
                              "(select item from set_aside where stage='fetch')").fetchone()[0])
con.close()
