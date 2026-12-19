import os
import json
import sqlite3

ROOT = os.path.join("/opt", "data", "querynz-estate")
DB_PATH = os.path.join(ROOT, "runtime", "db", "tenancy_tribunal.sqlite")
con = sqlite3.connect(DB_PATH)
cur = con.cursor()
print("with document:", list(cur.execute("select count(*) from orders where document is not null")))
print("with captured_at:", list(cur.execute("select count(*) from orders where captured_at is not null")))
print("2026-11 held rows sample:")
for row in cur.execute("select order_id, published_date, document, captured_at from orders "
                       "where substr(published_date,1,7)='2026-11' and document is not null limit 3"):
    print(" ", row)

# manifest freshness
for name in ("tenancy_tribunal",):
    mp = os.path.join(ROOT, "sources", name, "manifest.jsonl")
    print("manifest:", mp, os.path.exists(mp))
    if os.path.exists(mp):
        st = os.stat(mp)
        import datetime
        print("  mtime:", datetime.datetime.utcfromtimestamp(st.st_mtime).isoformat() + "Z", "size:", st.st_size)
con.close()
