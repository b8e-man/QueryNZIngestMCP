import os
import sqlite3

DB_PATH = os.path.join("/opt", "data", "querynz-estate", "runtime", "db", "tenancy_tribunal.sqlite")
con = sqlite3.connect(DB_PATH)
cur = con.cursor()
print("-- order for 14453320 --")
for row in cur.execute("select order_id, published_date, source_url, document from orders "
                       "where source_url like '%14453320%'"):
    print(row)
print("-- any other set_aside item that is a document url --")
for row in cur.execute("select item, stage, at from set_aside where item like '%search/Documents%'"):
    print(row)
con.close()
