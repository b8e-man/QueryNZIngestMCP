import sqlite3

con = sqlite3.connect("file:/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite?mode=ro", uri=True)
cur = con.cursor()

# active pass window started 09:41:00Z today (space-separated stamps: SQL now())
cur.execute("select count(*), min(captured_at), max(captured_at) from orders where captured_at >= ?", ("2026-12-18 09:41:00",))
n, lo, hi = cur.fetchone()
print("pass_window count=%s min=%s max=%s" % (n, lo, hi))

cur.execute("select substr(captured_at,1,13) h, count(*) from orders where captured_at >= ? group by h order by h", ("2026-12-18 09:41:00",))
for h, c in cur.fetchall():
    print("  hour %s -> %d" % (h, c))

cur.execute("select count(*), count(document) from orders")
tot, held = cur.fetchone()
print("totals total=%d held=%d pending=%d" % (tot, held, tot - held))

cur.execute("select count(*) from orders where document is null")
print("pending_total=%d" % cur.fetchone()[0])

cur.execute("select substr(published_date,1,7) m, count(*) from orders where document is null group by m order by m")
pend = cur.fetchall()
print("pending_by_month:", ", ".join("%s=%d" % (m, c) for m, c in pend))

cur.execute("select stage, count(*) from set_aside group by stage")
print("setaside:", cur.fetchall())

# minutes elapsed in the active window, from first capture to now
import datetime
now = None
n2, first, last = None, None, None
cur.execute("select min(captured_at), max(captured_at) from orders where date(captured_at)='2026-12-18'")
first, last = cur.fetchone()
print("today first/last:", first, last)
con.close()
