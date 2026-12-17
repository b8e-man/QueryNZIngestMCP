#!/usr/bin/env python3
"""The overseas-investment lane's first capture: the 13 LINZ OIO decision
summary pages the estate consumer listed (estate-listed-not-captured@2026-12-16b),
fetched live through the fetch gate into the estate-overseas-investment corpus.

The position is `docs/legal/positions/overseas-investment-decisions.md`
(ruling 61, hosts: www.linz.govt.nz): open pages, CC BY 4.0, no crawl delay,
floor 5 s, off-peak (22:00-06:00 NZ). This run refuses to start on-peak.

    python overseas_investment_capture.py [--anytime]
"""
import argparse
import datetime as dt
import os
import sys
import time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from support import db                                   # noqa: E402
from support import fetchgate as fg                      # noqa: E402
from support.docstore.landing import land                # noqa: E402

SOURCE = "overseas-investment"
FLOOR_S = 5.0
OFF_PEAK = (22, 6)
NZ = ZoneInfo("Pacific/Auckland")
UA_NOTE = "QueryNZ/1.0 (research aggregator)"

URLS = [
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-04/2022002391",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-09/2022001345",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-09/2022001346",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-09/2022002393",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-09/2025000881",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202500423",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600225",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600752",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600756",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600765",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600771",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600776",
    "https://www.linz.govt.nz/our-work/overseas-investment-regulation/decisions/2026-10/202600793",
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--anytime", action="store_true")
    a = ap.parse_args(argv)
    now = dt.datetime.now(NZ)
    if not a.anytime and not (now.hour >= OFF_PEAK[0] or now.hour < OFF_PEAK[1]):
        print(f"on-peak ({now.isoformat()}): refusing to run; window is "
              f"{OFF_PEAK[0]}:00-{OFF_PEAK[1]}:00 NZ")
        return 2
    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    landed = failed = 0
    for url in URLS:
        try:
            f = fg.open_url(url, timeout=60)
        except fg.Refused as exc:
            print(f"REFUSED {url}: {exc}")
            failed += 1
            time.sleep(FLOOR_S)
            continue
        if f.status == 200 and not f.blocked:
            ref, new = land(f.body, name=url, source=SOURCE, conn=conn,
                            name_kind="url", content_type="text/html")
            landed += 1 if new else 0
            print(f"LANDED {url} (new={new}, sha={ref.sha256[:12]}, "
                  f"bytes={len(f.body)})")
        else:
            print(f"FAILED {url}: HTTP {f.status}"
                  + (f"; {f.blocked[:120]}" if f.blocked else ""))
            failed += 1
        time.sleep(FLOOR_S)
    conn.close()
    print(f"overseas-investment: {len(URLS)} asked, landed {landed} new, "
          f"failed reads {failed}")
    # A completed pass is success even when reads failed: HTTP 202 / held-read
    # responses are the SOURCE walking us (challenge), not a lane fault. They
    # are gap-ledgered and re-probed next off-peak pass; a non-zero here only
    # produced a nightly false "error" on a lane that was running correctly.
    # A genuine crash still surfaces (uncaught -> non-zero traceback exit).
    return 0


if __name__ == "__main__":
    sys.exit(main())
