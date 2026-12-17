#!/usr/bin/env python3
"""Targeted FMA-17 rescue (estate-listed-not-captured@2026-12-16): the 17 asked
enforcement-case URLs are OLD slug shapes the newest-first cases/* walk hasn't
reached. CDX confirmed 200-captures at the exact addresses (fma17_cdx_
20261216.json). Fetch each newest capture id_ raw, land with the ORIGINAL URL
as name, source=fma — same path as wayback_rescue.py.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from wayback_rescue import UA, PAUSE_S                     # noqa: E402
from support import db, jobrun                             # noqa: E402
from support.docstore.landing import land                  # noqa: E402

CDX = "/opt/data/qnz-mcp/_build/fma17_cdx_20261216.json"

def main():
    cdx = json.load(open(CDX))
    started = jobrun.now()
    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    landed = failed = skipped = 0
    for orig, rows in sorted(cdx.items()):
        if not rows or rows[0] == "ERR" or not isinstance(rows[0], list):
            print("no cdx rows:", orig)
            failed += 1
            continue
        data_rows = [r for r in rows[1:] if len(r) >= 3 and r[2] == "200"]
        if not data_rows:
            print("no 200 capture:", orig)
            failed += 1
            continue
        ts = data_rows[-1][0]  # newest (rows are oldest->newest with limit=-3)
        snap = f"https://web.archive.org/web/{ts}id_/{orig}"
        req = urllib.request.Request(snap, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read()
        except Exception as exc:
            print(f"FAIL {orig[:90]}: {type(exc).__name__}")
            failed += 1
            time.sleep(PAUSE_S)
            continue
        if len(body) < 4000:
            print(f"SUSPECT-SMALL {orig[:90]}: {len(body)}B")
        fetched = dt.datetime.strptime(ts, "%Y%m%d%H%M%S") \
            .replace(tzinfo=dt.timezone.utc).isoformat()
        ref, new = land(body, name=orig, source="fma", conn=conn,
                        name_kind="url", fetched_at=fetched, content_type="")
        with conn.transaction():
            conn.execute(
                "INSERT INTO docs.names (sha256, name, kind) VALUES (%s, %s, %s) "
                "ON CONFLICT DO NOTHING", (ref.sha256, snap, "wayback"))
        if new:
            landed += 1
            print(f"landed {len(body)}B ts={ts} {orig}")
        else:
            skipped += 1
            print(f"already-held {orig}")
        time.sleep(PAUSE_S)
    conn.close()
    detail = (f"fma17 targeted rescue: landed {landed}, already-held {skipped}, "
              f"failed {failed} of {len(cdx)}")
    print(detail)
    jobrun.record("qv4-fma17-rescue", failed == 0, detail, started,
                  {"landed": landed, "failed": failed, "skipped": skipped})

if __name__ == "__main__":
    main()
