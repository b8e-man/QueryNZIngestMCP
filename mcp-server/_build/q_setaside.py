import sqlite3

DB = "/opt/data/querynz-db/placeholder"
DB = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
print("set_aside today:")
for r in c.execute("select stage, item, reason, at from set_aside order by at desc limit 12"):
    print(" ", r)
print()
print("set_aside counts by stage/reason prefix:")
for r in c.execute("select stage, substr(reason,1,40), count(*) from set_aside group by 1,2"):
    print(" ", r)
print()
print("listing rows by month (last 4):")
for r in c.execute("select month, num_found, rows_read, whole, read_at from listings order by read_at desc limit 4"):
    print(" ", r)
