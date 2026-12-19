import sqlite3
db = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
con = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
cur = con.cursor()
cur.execute("select name from sqlite_master where type='table'")
tabs = [r[0] for r in cur.fetchall()]
print("tables:", tabs)
for t in tabs:
    cur.execute("pragma table_info(%s)" % t)
    cols = [r[1] for r in cur.fetchall()]
    print("  %s: %s" % (t, cols))
con.close()
