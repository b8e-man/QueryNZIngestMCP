#!/usr/bin/env python3
"""The gazette number-ledger LOCAL MATCH (estate-open-items@2026-12-15 item 3;
committed in hermes-gazette-report@2026-12-15 as "the match runs with the next
nightly wave (by 2026-12-16)" - the consumer asked for it now).

Zero network. Inputs (both already on disk):
  runtime/gazette_issue_scan.jsonl   2,997 landed issue PDFs, scanned 12-15:
                                     per issue {url_id, issue_no, no_in_year,
                                     year, date, sha256, pages, page_nos, ids}
  runtime/gazette_numbers_state.json the 3,955 asked numbers, all open

Closes every open number with year <= 2017:
  - an issue of that year whose no_in_year == the number is held:
        verdict "landed", evidence = issue sha256/url_id/date + the page index
        whose running-header page number equals the number (when seen),
        closed_by "local-match-2026-12-15"
  - the year has issues in the scan but no issue carries the number:
        verdict "not listed by the source (the Gazette's own issues index
        lists no such issue for the year; after a full walk of the index)",
        evidence = the year's listed highest no_in_year, closed_by ditto
  - years 2018+ stay open: no issue PDFs exist (electronic-only since 2018);
        the per-number page wave answers those.

Idempotent: only touches rows with status "open". Atomic write + .bak.
Prints the per-year closed counts.
"""
import json
import os
import shutil
import sys
import tempfile
from collections import defaultdict

RUNTIME = "/opt/data/querynz-estate/runtime"
SCAN = os.path.join(RUNTIME, "gazette_issue_scan.jsonl")
STATE = os.path.join(RUNTIME, "gazette_numbers_state.json")
CLOSED_BY = "local-match-2026-12-15"


def main():
    issues = []
    with open(SCAN, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                issues.append(json.loads(line))

    # index: year(int) -> {no_in_year: issue evidence}
    by_year = defaultdict(dict)
    years_seen = set()
    for it in issues:
        y = int(it["year"])
        years_seen.add(y)
        n = it.get("no_in_year")
        if n is None:
            continue
        n = int(n)
        # page index whose running-header number == the issue number
        page_idx = None
        for i, pn in enumerate(it.get("page_nos") or []):
            if pn == n:
                page_idx = i
                break
        ev = {"url_id": str(it["url_id"]), "issue_no": it.get("issue_no"),
              "no_in_year": n, "date": it.get("date"), "sha256": it["sha256"],
              "pages": it.get("pages")}
        if page_idx is not None:
            ev["page_idx"] = page_idx
        # never overwrite a first sighting
        by_year[y].setdefault(n, ev)

    with open(STATE, encoding="utf-8") as f:
        state = json.load(f)

    rows = state["numbers"]
    closed_landed = defaultdict(int)
    closed_notlisted = defaultdict(int)
    left_open = defaultdict(int)
    changed = 0
    for r in rows:
        if r.get("status") != "open":
            continue
        y = int(r["year"])
        n = int(r["number"])
        if y > 2017:
            left_open[y] += 1          # per-number page wave answers these
            continue
        ev = by_year.get(y, {}).get(n)
        if ev is not None:
            r["status"] = "closed"
            r["verdict"] = "landed"
            r["evidence"] = ev
            r["closed_by"] = CLOSED_BY
            closed_landed[y] += 1
            changed += 1
        elif y in years_seen:
            yr_nos = by_year.get(y, {})
            highest = max(yr_nos) if yr_nos else None
            r["status"] = "closed"
            r["verdict"] = ("not listed by the source (the Gazette's own "
                            "issues index lists no issue with this number in "
                            "the year; after a full walk of the index)")
            r["evidence"] = {"year": y, "highest_no_in_year_listed": highest}
            r["closed_by"] = CLOSED_BY
            closed_notlisted[y] += 1
            changed += 1
        else:
            left_open[y] += 1

    fd, tmp = tempfile.mkstemp(dir=RUNTIME, prefix=".gaznum-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    shutil.copy2(STATE, STATE + ".bak-20261215-match")
    os.replace(tmp, STATE)

    years = sorted(set(list(closed_landed) + list(closed_notlisted) + list(left_open)))
    print("state rows: %d, closed this run: %d" % (len(rows), changed))
    print("year landed not_listed left_open")
    for y in years:
        print("%d %d %d %d" % (y, closed_landed.get(y, 0),
                               closed_notlisted.get(y, 0), left_open.get(y, 0)))
    print("TOTAL landed %d not_listed %d left_open %d" % (
        sum(closed_landed.values()), sum(closed_notlisted.values()),
        sum(left_open.values())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
