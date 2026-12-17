#!/usr/bin/env python3
"""Re-read the REA documents whose stored bytes are missing, for the years the
consumer named (2024, 2022 — plus any other missing in 2019-2025).

Bytes-only repair: the enumeration already holds every case and document row;
only the stored copy is gone. One request at a time, 5 s floor, gate-aware,
through the same writer the lane uses.

    python3 rea_refetch_missing_20261218.py [--budget-s 900]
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

import support.fetchgate as fg                                     # noqa: E402
from support import db, jobrun                                     # noqa: E402
from registers.real_estate_authority.capture import Tables, SCHEMA, landing, FLOOR_S, HOST  # noqa: E402

STORE = "/opt/data/querynz-estate/store"
GAPS = "/opt/data/querynz-estate/gaps/rea_short_20261218.jsonl"
YEARS = (2019, 2020, 2022, 2024, 2025)
JOB = "qv4-rea-refetch-20261218"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget-s", type=float, default=900)
    ap.add_argument("--max-items", type=int, default=400)
    a = ap.parse_args(argv)
    started = jobrun.now()
    clock = __import__("time").monotonic
    t0 = clock()
    pacer = fg.Pacer()
    landed = failed = 0
    stopped = ""
    with db.connect(db.OWNER_KEY, "querynz_v4", autocommit=True) as conn:
        conn.execute("SET statement_timeout = '60s'")
        t = Tables(conn, SCHEMA)
        marks = ",".join(["%s"] * len(YEARS))
        rows = conn.execute(
            f"SELECT c.year, c.case_id, d.source_url, d.document FROM {SCHEMA}.cases c "
            f"JOIN {SCHEMA}.documents d ON d.case_id = c.case_id "
            f"WHERE c.year IN ({marks}) AND d.source_url IS NOT NULL "
            f"ORDER BY c.year DESC, c.case_id DESC", YEARS).fetchall()
        land_fn = landing(conn)
        missing = [(y, cid, u, doc) for (y, cid, u, doc) in rows
                   if not doc or not os.path.exists(os.path.join(STORE, doc[:2], doc))]
        print(f"REA documents missing bytes in the asked years: {len(missing)} of {len(rows)}")
        for i, (y, cid, url, doc) in enumerate(missing):
            if clock() - t0 >= a.budget_s or landed + failed >= a.max_items:
                stopped = "budget spent"
                break
            if (why := fg.refused_by(HOST)) is not None:
                stopped = f"held: the fetch gate holds {HOST} ({why})"
                break
            pacer.wait(HOST, FLOOR_S)
            try:
                f = fg.open_url(url, timeout=60)
            except fg.Refused:
                raise
            except Exception as exc:  # noqa: BLE001
                failed += 1
                with open(GAPS, "a", encoding="utf-8") as g:
                    g.write(json.dumps({"source": SCHEMA, "year": y, "case_id": cid, "url": url,
                                        "reason": f"transport: {type(exc).__name__}: {str(exc)[:160]}",
                                        "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}) + "\n")
                continue
            if f.status != 200 or not f.body.startswith(b"%PDF"):
                failed += 1
                with open(GAPS, "a", encoding="utf-8") as g:
                    g.write(json.dumps({"source": SCHEMA, "year": y, "case_id": cid, "url": url,
                                        "reason": f"HTTP {f.status}" + ("" if f.status != 200 else ", not a PDF"),
                                        "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}) + "\n")
                continue
            ref, _new = land_fn(f.body, name=url, source=SCHEMA, name_kind="url",
                                content_type="application/pdf")
            conn.execute(f"UPDATE {SCHEMA}.documents SET document = %s WHERE case_id = %s AND source_url = %s",
                         (ref.sha256, cid, url))
            landed += 1
            if landed % 10 == 0:
                print(f"  {landed} landed, {failed} failed, last year {y}")
    detail = f"{landed} re-read whole, {failed} failed reads; {stopped or 'done'}"
    print("real_estate_authority: " + detail)
    jobrun.record(JOB, not stopped.startswith("stopped"), detail, started, {"landed": landed, "failed": failed})
    return 0


if __name__ == "__main__":
    sys.exit(main())
