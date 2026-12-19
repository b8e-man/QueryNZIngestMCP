import os
import sqlite3

DB_PATH = os.path.join("/opt", "data", "querynz-estate", "runtime", "db", "tenancy_tribunal.sqlite")
con = sqlite3.connect(DB_PATH)
cur = con.cursor()
print("-- captures after 2026-12-17 20:00 --")
print(list(cur.execute("select count(*), min(captured_at), max(captured_at) from orders "
                       "where captured_at >= '2026-12-17 20:00'")))
print("-- 10-min buckets --")
for b, n in cur.execute(
        "select substr(captured_at,1,15) b, count(*) from orders "
        "where captured_at >= '2026-12-17 20:00' group by b order by b"):
    print(" ", b, n)
print("-- 2026-11 held:", list(cur.execute(
    "select count(*) from orders where substr(published_date,1,7)='2026-11' and document is not null")))
con.close()
