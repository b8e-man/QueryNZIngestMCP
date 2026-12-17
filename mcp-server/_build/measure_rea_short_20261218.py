"""Measure the tenancy + REA shortfall ask from the lane databases (read-only)."""
import sqlite3, json, os

OUT = {}
TEN = "/opt/data/querynz-estate/runtime/db/tenancy_tribunal.sqlite"
REA = "/opt/data/querynz-estate/runtime/db/real_estate_authority.sqlite"

conn = sqlite3.connect("file:" + TEN + "?mode=ro", uri=True)
OUT["tenancy_tables"] = [r[0] for r in conn.execute("select name from sqlite_master where type='table'")]
months = ["2025-09", "2025-10", "2026-09", "2026-10", "2026-11", "2026-12"]
per = {}
for m in months:
    o, c = conn.execute("select count(*), count(document) from orders where substr(published_date,1,7)=?", (m,)).fetchone()
    per[m] = {"orders": o, "captured": c, "uncaptured": o - c}
# set-aside fetch rows for the five asked months
try:
    rows = conn.execute(
        "select substr(o.published_date,1,7) m, count(*) from set_aside s join orders o on o.source_url=s.item "
        "where s.stage='fetch' group by 1 order by 1 desc limit 12").fetchall()
    OUT["setaside_fetch_by_month"] = rows
except Exception as e:
    OUT["setaside_fetch_by_month"] = "err:" + str(e)
OUT["tenancy_by_month"] = per
OUT["tenancy_totals"] = list(conn.execute("select count(*), count(document) from orders").fetchone())
OUT["tenancy_listings"] = [list(r) for r in conn.execute(
    "select month, num_found, rows_read, read_at from listings where substr(month,1,7) in (%s) order by month"
    % ",".join("?" * len(months)), [m[:7] for m in months])]
OUT["tenancy_listings_recent"] = [list(r) for r in conn.execute(
    "select month, num_found, rows_read, read_at from listings order by month desc limit 6")]
OUT["newest_capture"] = list(conn.execute(
    "select max(published_date), count(*) from orders where document is not null").fetchone())
conn.close()

c2 = sqlite3.connect("file:" + REA + "?mode=ro", uri=True)
OUT["rea_tables"] = [r[0] for r in c2.execute("select name from sqlite_master where type='table'")]
rea = {}
for y in ["2019", "2020", "2022"]:
    cases = c2.execute("select count(*) from cases where year=?", (y,)).fetchone()[0]
    docs = c2.execute("select count(*) from documents d join cases c on c.case_id=d.case_id where c.year=?", (y,)).fetchone()[0]
    with_doc = c2.execute("select count(distinct c.case_id) from cases c join documents d on d.case_id=c.case_id where c.year=?", (y,)).fetchone()[0]
    r = c2.execute("select num_found, read_at from listings where year=? order by read_at desc limit 1", (y,)).fetchone()
    rea[y] = {"cases": cases, "cases_with_document": with_doc, "documents": docs,
              "listing_num_found": r[0] if r else None, "listing_read_at": str(r[1]) if r else None}
OUT["rea_by_year"] = rea
OUT["rea_totals"] = list(c2.execute("select count(*), count(document) from documents").fetchone())
c2.close()

for name in ["estate-tenancy_tribunal", "estate-real_estate_authority"]:
    p = "/opt/data/querynz-estate/state/" + name + ".withdrawn.jsonl"
    n = sum(1 for _ in open(p)) if os.path.exists(p) else None
    OUT.setdefault("withdrawn_lines", {})[name] = n

print(json.dumps(OUT, indent=1, default=str))
