import json, sqlite3, os, urllib.request

R = '/opt/data/querynz-estate/runtime'
out = {}

# ---- tenancy ----
db = os.path.join(R, 'db', 'tenancy_tribunal.sqlite')
c = sqlite3.connect('file:' + db + '?mode=ro', uri=True)
tot, held = c.execute("select count(*), count(document) from orders").fetchone()
out['tenancy_totals'] = {'enumerated': tot, 'held': held, 'pending': tot - held}
months = ['2025-09', '2025-10', '2026-09', '2026-10', '2026-11', '2026-12']
mt = {}
for m in months:
    n, h = c.execute("select count(*), count(document) from orders where substr(published_date,1,7)=?", (m,)).fetchone()
    mt[m] = {'enumerated': n, 'held': h, 'missing': n - h}
out['tenancy_by_month'] = mt
years = {}
for y in ['2025', '2026']:
    n, h = c.execute("select count(*), count(document) from orders where substr(published_date,1,4)=?", (y,)).fetchone()
    years[y] = {'enumerated': n, 'held': h, 'missing': n - h}
out['tenancy_by_year'] = years
# last listing counts
try:
    cols = [r[1] for r in c.execute("pragma table_info(listings)")]
    out['listings_cols'] = cols
    rows = c.execute("select * from listings order by rowid desc limit 8").fetchall()
    out['listings_last'] = [dict(zip(cols, r)) for r in rows]
except Exception as e:
    out['listings_err'] = str(e)
# the 12 uncaptured rows
out['uncaptured'] = [dict(zip(['order_id', 'published_date', 'source_url'],
                              r)) for r in c.execute(
    "select order_id, published_date, source_url from orders where document is null order by published_date")]
sa = c.execute("select item, stage, reason, at from set_aside where stage='fetch'").fetchall()
out['set_aside_fetch'] = [dict(zip(['item', 'stage', 'reason', 'at'], r)) for r in sa]
c.close()

# ---- REA ----
rdb = os.path.join(R, 'db', 'real_estate_authority.sqlite')
out['rea_exists'] = os.path.exists(rdb)
if os.path.exists(rdb):
    c2 = sqlite3.connect('file:' + rdb + '?mode=ro', uri=True)
    tables = [r[0] for r in c2.execute("select name from sqlite_master where type='table'")]
    out['rea_tables'] = tables
    main = 'orders' if 'orders' in tables else ('cases' if 'cases' in tables else None)
    if main:
        cols = [r[1] for r in c2.execute("pragma table_info(%s)" % main)]
        out['rea_cols'] = cols
        datecol = 'published_date' if 'published_date' in cols else None
        doccol = 'document' if 'document' in cols else None
        if datecol and doccol:
            ta, ha = c2.execute("select count(*), count(document) from " + main).fetchone()
            out['rea_totals'] = {'enumerated': ta, 'held': ha, 'missing': ta - ha}
            ry = {}
            for y in ['2019', '2020', '2022']:
                n, h = c2.execute("select count(*), count(document) from " + main + " where substr(published_date,1,4)=?", (y,)).fetchone()
                ry[y] = {'enumerated': n, 'held': h, 'missing': n - h}
            out['rea_by_year'] = ry
            # newest landing
            mn, mx = c2.execute("select min(captured_at), max(captured_at) from " + main + " where document is not null").fetchone() if 'captured_at' in cols else (None, None)
            out['rea_capture_span'] = [mn, mx]
    c2.close()

print(json.dumps(out, indent=1, default=str))
