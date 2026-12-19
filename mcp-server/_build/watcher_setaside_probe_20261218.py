import os
import sqlite3

DB_PATH = os.path.join("/opt", "data", "querynz-estate", "runtime", "db", "tenancy_tribunal.sqlite")
con = sqlite3.connect(DB_PATH)
cur = con.cursor()
print("orders cols:", [r[1] for r in cur.execute("pragma table_info(orders)")])
print("set_aside cols:", [r[1] for r in cur.execute("pragma table_info(set_aside)")])
print()
print("-- set_aside stage=fetch rows --")
for row in cur.execute("select * from set_aside where stage='fetch'"):
    print(row)
print()
print("-- uncaptured by month --")
for m, n in cur.execute(
        "select substr(published_date,1,7) m, count(*) from orders "
        "where document is null group by m order by m"):
    print(m, n)
con.close()
