#!/usr/bin/env python3
"""JDO District Court targeted year-walk (estate-district-court-now@2026-12-09).

Court value vocabulary verified live 2026-12-10 against the API's own
taxonomy endpoint (jdo-taxonomy-api/courts): ten courts, UPPERCASE names,
some with trailing spaces. The ten courts sum exactly to the 'All' count,
so JDO itself carries NO tribunals - the estate tribunal lanes (tenancy,
ipt, arla, hpdt, teachers, era, hrrt, coroners) come from other sources
and are already queued ahead.

This walk:
  1. DISTRICT COURT: every year 2026->2005 newest-first, paging the year
     windows, deduping every URL against queue.jsonl + done.jsonl.
  2. All other JDO courts: first-page year counts only (listing queries,
    cheap) so the reply table is complete per court and year.
  3. New DC rows PREPENDED to the front of queue.jsonl in file order so
     the 5-minute capture tick drains them first.

Standing rules honoured: whole as fetched (discovery only here - the tick
fetches bytes), one request at a time, polite floor between calls, a
failed read is logged and never retried more than once. Nothing is
fetched twice.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jdo_backwalk import API, UA, QUEUE_F, DONE_F  # verified API + paths

COURT_TAG = "district-court"   # matches court_scraper COURT_BY_CITE slug
SOURCE = "jdo_dc_walk"
PAGE_SLEEP = 1.4               # polite floor between API calls
PAGE_SIZE_CUTOFF = 50          # results-per-page; <50 ends the window
YEARS = list(range(2026, 2004, -1))   # newest-first; nothing pre-2005 (verified)
LOGS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "logs", "jdo_dc_walk.log")
RESULTS_F = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "jdo_dc_walk_results.json")

# Ten court values exactly as the taxonomy endpoint returns them.
COURTS = [
    "SUPREME COURT", "COURT OF APPEAL", "HIGH COURT", "EMPLOYMENT COURT",
    "ENVIRONMENT COURT ", "DISTRICT COURT", "FAMILY COURT", "YOUTH COURT",
    "M\u0100ORI APPELLATE COURT", "M\u0100ORI LAND COURT ",
]

failed_reads = []   # {host, at, reason, context}


def log(msg):
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    line = f"{stamp} {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOGS), exist_ok=True)
    with open(LOGS, "a") as f:
        f.write(line + "\n")


def year_window(y):
    return f"['{y}-1-1T00:00:00Z','{y}-12-31T23:59:59Z']"


def fetch_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def query(params, context):
    """One API call with a single retry after a pause; failures recorded."""
    qs = urllib.parse.urlencode(params)
    for attempt in (1, 2):
        try:
            return fetch_json(f"{API}?{qs}")
        except Exception as e:
            reason = f"{type(e).__name__}: {e}"
            if attempt == 2:
                failed_reads.append({
                    "host": "www.justice.govt.nz",
                    "at": datetime.now(timezone.utc).isoformat(
                        timespec="seconds"),
                    "reason": reason,
                    "context": context,
                })
                log(f"FAILED READ {context} attempt {attempt}: {reason}")
                return None
            log(f"transient {context} attempt {attempt}: {reason}; retrying")
            time.sleep(3.0)


def load_known():
    known = set()
    for path in (QUEUE_F, DONE_F):
        if os.path.exists(path):
            with open(path) as f:
                for line in f:
                    try:
                        known.add(json.loads(line)["url"])
                    except Exception:
                        pass
    return known


def main():
    t0 = time.time()
    known = load_known()
    log(f"walk start: known urls queue+done = {len(known)}")

    stats = {}   # court -> {year: {"listed": n, "new": n, "held": n}}
    dc_rows = []  # new DC rows, newest-first as discovered

    for court in COURTS:
        stats.setdefault(court, {})
        is_dc = court == "DISTRICT COURT"
        for y in YEARS:
            win = year_window(y)
            page = 1
            listed = seen = new = held = 0
            while True:
                data = query({"court": court, "judgmentDate": win,
                              "page": str(page)},
                             context=f"{court.strip()} {y} page {page}")
                if data is None:
                    break
                if page == 1:
                    listed = data.get("count", 0)
                results = data.get("results") or []
                if not results:
                    break
                seen += len(results)
                for r in results:
                    u = r.get("url", "")
                    if not u.lower().endswith(".pdf"):
                        continue
                    u = urllib.parse.urljoin("https://www.justice.govt.nz", u)
                    if u in known:
                        held += 1
                        continue
                    known.add(u)
                    new += 1
                    if is_dc:
                        dc_rows.append({
                            "url": u, "court": COURT_TAG,
                            "source": SOURCE,
                            "case_name": r.get("caseName", ""),
                        })
                if not is_dc or len(results) < PAGE_SIZE_CUTOFF:
                    break
                page += 1
                time.sleep(PAGE_SLEEP)
            stats[court][y] = {"listed": listed, "seen": seen,
                               "new": new, "held": held}
            if listed or new or held:
                log(f"{court.strip()} {y}: listed={listed} seen={seen} "
                    f"new={new} held={held}")
            time.sleep(PAGE_SLEEP)
        if time.time() - t0 > 420:
            log("time budget reached; stopping court loop early")
            break

    # Prepend DC rows at the FRONT of the queue, in file order.
    if dc_rows:
        with open(QUEUE_F) as f:
            existing = f.readlines()
        out = [json.dumps(r, ensure_ascii=False) + "\n" for r in dc_rows]
        out += existing
        tmp = QUEUE_F + ".tmp-dcwalk"
        with open(tmp, "w") as f:
            f.writelines(out)
        os.replace(tmp, QUEUE_F)
        log(f"prepended {len(dc_rows)} district-court rows to queue front "
            f"(queue now {len(out)} lines)")
    else:
        log("no new district-court rows to prepend")

    result = {
        "walked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dc_rows_prepended": len(dc_rows),
        "stats": stats,
        "failed_reads": failed_reads,
    }
    with open(RESULTS_F, "w") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    log(f"done: dc_new={len(dc_rows)} failed_reads={len(failed_reads)} "
        f"elapsed={int(time.time()-t0)}s -> {RESULTS_F}")


if __name__ == "__main__":
    main()
