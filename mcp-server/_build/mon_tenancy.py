import sqlite3

c = sqlite3.connect("file:/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite?mode=ro", uri=True)
today = c.execute(
    "select count(*), min(captured_at), max(captured_at) from orders "
    "where captured_at >= '2026-12-18 00:00'").fetchone()
pend = c.execute(
    "select count(*) from orders where document is null and order_id not in "
    "(select item from set_aside where stage='fetch')").fetchone()[0]
held = c.execute("select count(*) from orders where document is not null").fetchone()[0]
print("landed_today=%s first=%s last=%s pending=%s held_total=%s" % (today[0], today[1], today[2], pend, held))
