import sqlite3, os
db = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
con = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
cur = con.cursor()
cur.execute("select count(*), count(document) from tenancy_tribunal.orders")
tot, held = cur.fetchone()
print("orders total=%d held=%d pending=%d" % (tot, held, tot - held))
print("\n-- landings by hour (last 14h) --")
cur.execute("""select substr(captured_at,1,13) h, count(*)
               from tenancy_tribunal.orders
               where captured_at >= '2026-12-17 20:00'
               group by h order by h""")
for h, n in cur.fetchall():
    print("  %s  %d" % (h, n))
print("\n-- last 30 min --")
cur.execute("""select count(*), min(captured_at), max(captured_at)
               from tenancy_tribunal.orders
               where captured_at >= '2026-12-18 09:35'""")
print("  ", cur.fetchone())
print("\n-- set_aside recent --")
cur.execute("select stage, item, reason, at from tenancy_tribunal.set_aside order by at desc limit 8")
for r in cur.fetchall():
    print("  ", r)
print("\n-- pending by month --")
cur.execute("""select substr(published_date,1,7) m, count(*)
               from tenancy_tribunal.orders where document is null
               group by m order by m""")
rows = cur.fetchall()
for m, n in rows:
    print("  %s %d" % (m, n))
print("  TOTAL pending", sum(n for _, n in rows))
con.close()
