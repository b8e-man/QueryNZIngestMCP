#!/usr/bin/env python3
"""Catch-up pass for the tenancy months named in estate-tenancy-rea-short@2026-12-18.

Fetches the listed orders the corpus lacks for 2025-09, 2025-10, 2026-09,
2026-10, 2026-11 — NEWEST MONTH FIRST (Arthur's standing preference), oldest
order first inside a month — through the lane's own gate + landing wrapper, so
every row lands in the lane's exact shape. One request at a time, 5 s floor.

    python3 short_tribunal_catchup_20261218.py --budget-s 1500 --max-items 400
"""
import argparse
import datetime as dt
import json
import os
import sys

os.environ.setdefault("QV4_LIVE", "/opt/data/querynz-estate/runtime/live")
os.environ.setdefault("QV4_DOCS", "/opt/data/querynz-estate/store")
os.environ.setdefault("QV4_SOURCES", "/opt/data/querynz-estate/sources")
os.environ.setdefault("QV4_POSITIONS", "/opt/data/querynz-estate/docs/legal/positions")

RUNTIME = "/opt/data/querynz-estate/runtime"
sys.path.insert(0, RUNTIME)

import support.fetchgate as fg                                    # noqa: E402
from support import db, jobrun                                    # noqa: E402
from registers.tenancy_tribunal.capture import (Tables, Run, landing,   # noqa: E402
                                                SOURCE, SCHEMA)

MONTHS = ["2026-11", "2026-10", "2026-09", "2025-10", "2025-09"]
JOB = "qv4-tenancy-short-catchup-20261218"


def month_counts(conn):
    out = {}
    for m in MONTHS:
        r = conn.execute(
            f"SELECT count(*) AS n, count(document) AS held FROM {SCHEMA}.orders "
            f"WHERE to_char(published_date,'YYYY-MM') = %s", (m,)).fetchone()
        out[m] = {"orders": r[0], "held": r[1]}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget-s", type=float, default=1500)
    ap.add_argument("--max-items", type=int, default=400)
    a = ap.parse_args(argv)
    started = jobrun.now()
    with db.connect(db.OWNER_KEY, "querynz_v4", autocommit=True) as conn:
        conn.execute("SET statement_timeout = '60s'")
        t = Tables(conn, SCHEMA)
        t.create()
        if not t.try_lock():
            print("another run holds the lane; nothing asked")
            return 0
        before = month_counts(conn)

        def pending(limit):
            cur = conn.execute(
                f"SELECT order_id, source_url FROM {SCHEMA}.orders "
                f"WHERE document IS NULL "
                f"AND to_char(published_date,'YYYY-MM') = ANY(%s) "
                f"AND order_id NOT IN (SELECT item FROM {SCHEMA}.set_aside WHERE stage='fetch') "
                f"ORDER BY to_char(published_date,'YYYY-MM') DESC, published_date, order_id "
                f"LIMIT %s", (MONTHS, limit))
            return [(r[0], r[1]) for r in cur]

        t.pending = pending
        run = Run(t, land_fn=landing(conn), budget_s=a.budget_s, max_items=a.max_items, anytime=True)
        run.fetch_pending()          # walks the scoped queue; counts live on the run
        out = run.counts
        after = month_counts(conn)
        delta = {m: after[m]["held"] - before[m]["held"] for m in MONTHS}
        print(json.dumps({"counts": out, "stopped": run.stopped,
                          "before": before, "after": after, "landed_by_month": delta},
                         indent=1))
        ok = not run.stopped.startswith("stopped:")
        detail = (f"{out['requests']} requests, {out['landed']} landed, "
                  f"{out['already_held']} already held, {out['set_aside']} set aside; "
                  f"{run.stopped or 'done'}")
        jobrun.record(JOB, ok, detail, started, out)
        print(SOURCE + ": " + detail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
