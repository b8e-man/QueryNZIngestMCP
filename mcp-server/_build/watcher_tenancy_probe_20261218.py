import os
import sqlite3

DB_PATH = os.path.join("/opt", "data", "querynz-estate", "runtime", "db", "tenancy_tribunal.sqlite")
con = sqlite3.connect(DB_PATH)
cur = con.cursor()
print("tables:", [r[0] for r in cur.execute("select name from sqlite_master where type='table'")])
print("-- per month from 2025-09 --")
for m, tot, held in cur.execute(
        "select substr(published_date,1,7) m, count(*), count(document) from orders "
        "where published_date >= '2025-09-01' group by m order by m"):
    print(f"{m}  total={tot}  held={held}  uncaptured={tot - held}")
print("-- overall:", list(cur.execute("select count(*), count(document) from orders")))
print("-- set_aside by stage --")
for st, n in cur.execute("select stage, count(*) from set_aside group by stage"):
    print(" ", st, n)
print("-- max held date:", list(cur.execute("select max(published_date) from orders where document is not null")))
con.close()
