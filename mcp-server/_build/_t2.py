import sqlite3
db = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
con = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
cur = con.cursor()
cur.execute("select count(*), count(document) from orders")
tot, held = cur.fetchone()
print("orders total=%d held=%d pending=%d" % (tot, held, tot - held))
print("\n-- landings by hour since 2026-12-17 21:00 --")
cur.execute("""select substr(captured_at,1,13) h, count(*) from orders
               where captured_at >= '2026-12-17 21:00' group by h order by h""")
for h, n in cur.fetchall():
    print("  %s  %d" % (h, n))
print("\n-- since the 09:41Z repair --")
cur.execute("""select count(*), min(captured_at), max(captured_at) from orders
               where captured_at >= '2026-12-18 09:41'""")
c, mn, mx = cur.fetchone()
print("  landed=%s  %s -> %s" % (c, mn, mx))
print("\n-- set_aside by stage / keying --")
cur.execute("select stage, count(*) from set_aside group by stage")
for r in cur.fetchall():
    print("  ", r)
cur.execute("select stage, item, reason, at from set_aside order by at desc limit 6")
for r in cur.fetchall():
    print("  recent:", r)
print("\n-- pending by month --")
cur.execute("""select substr(published_date,1,7) m, count(*) from orders
               where document is null group by m order by m""")
rows = cur.fetchall()
for m, n in rows:
    print("  %s %d" % (m, n))
print("  TOTAL pending", sum(n for _, n in rows))
con.close()
