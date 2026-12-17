#!/usr/bin/env python3
"""Gazette number-ledger LOCAL MATCH, notice-id axis (corrected 2026-12-15).

Why this exists: the first attempt (gazette_local_match_20261215.py, 08:38Z)
matched the consumer's NUMBER against the ISSUE number within a year. That is
the wrong axis: the asked numbers run to 9,389 in 2000 while a year has <= 250
issues, so it "closed" 1,585 rows (34 as landed by coincidence, 1,551 as "not
listed") on an axis that cannot answer them. State was restored from
runtime/gazette_numbers_state.json.bak-20261215-match before this run.

The right axis: the consumer's numbers are notice numbers inside each year's
Gazettes (<year>-<code><n>, e.g. 2003-al8420). This pass reads the HELD issue
PDFs (zero network), extracts every printed notice id it can find, and closes
an asked number only when a held issue of that year carries that number.

Two printed shapes are extracted:
  A  <year>-<code><n>            (printed in the PDFs from 2014 on)
  B  <code><n> as a whole line   (printed in the PDFs up to 2013, e.g. al8420)

Verdicts:
  landed                     an issue of that year carries the number
                             (evidence: code, issue url_id, date, sha256, page)
  not listed by the source   the year's every held issue printed machine-
                             readable notice ids and none carries the number
  (left open)                the year's PDFs carry no machine-readable notice
                             ids: the local match cannot answer it and says so
                             - they need the per-number page path.

Usage:
  gazette_local_match3.py [--write] [--workers N] [--years 2000-2017]
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import warnings
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

warnings.filterwarnings("ignore")
import logging

logging.getLogger("pypdf").setLevel(logging.CRITICAL)

RUNTIME = "/opt/data/querynz-estate/runtime"
SCAN = os.path.join(RUNTIME, "gazette_issue_scan.jsonl")
STATE = os.path.join(RUNTIME, "gazette_numbers_state.json")
CLOSED_BY = "local-match-notice-ids-2026-12-15"

ID_A = re.compile(r"\b((?:19|20)\d\d)-([a-z]{1,4})(\d{1,6})\b")
ID_B = re.compile(r"^\s*([a-z]{2,4})(\d{3,6})\s*$")


def scan_one(job):
    """One issue -> wanted-number hits + how much printed id text it carried."""
    path, year, wanted = job
    import pypdf

    want = set(wanted)
    got = {}
    tokens = 0
    text_chars = 0
    try:
        r = pypdf.PdfReader(path)
        for i, pg in enumerate(r.pages):
            try:
                text = pg.extract_text() or ""
            except Exception:  # noqa: BLE001
                continue
            text_chars += len(text)
            if not text:
                continue
            for mo in ID_A.finditer(text):
                yy, code, n = mo.groups()
                if yy == year:
                    tokens += 1
                    n = int(n)
                    if n in want and n not in got:
                        got[n] = [code, i]
            for line in text.split("\n"):
                m = ID_B.match(line)
                if m:
                    tokens += 1
                    n = int(m.group(2))
                    if n in want and n not in got:
                        got[n] = [m.group(1), i]
    except Exception as e:  # noqa: BLE001
        return {"path": path, "error": str(e)[:160], "got": {}, "tokens": 0,
                "chars": 0}
    return {"path": path, "got": got, "tokens": tokens, "chars": text_chars}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--years", default="2000-2017")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.years.split("-"))

    state = json.load(open(STATE, encoding="utf-8"))
    rows = state["numbers"]
    wanted = defaultdict(set)
    for r in rows:
        y = int(r["year"])
        if lo <= y <= hi and r.get("status") == "open":
            wanted[y].add(int(r["number"]))

    issues = []
    for line in open(SCAN, encoding="utf-8"):
        d = json.loads(line)
        if "error" in d:
            continue
        y = int(d["year"])
        if lo <= y <= hi and y in wanted:
            issues.append(d)

    jobs, meta = [], {}
    for d in issues:
        if not os.path.exists(d.get("file", "")):
            continue
        jobs.append((d["file"], d["year"], sorted(wanted[int(d["year"])])))
        meta[d["file"]] = d
    print(f"issues to read: {len(jobs)} (years {lo}-{hi}); "
          f"asked numbers in scope: {sum(len(v) for v in wanted.values())}",
          flush=True)

    hits = defaultdict(dict)          # year -> number -> evidence
    per_year = defaultdict(lambda: {"issues": 0, "issues_with_ids": 0,
                                    "tokens": 0, "errors": 0})
    done = 0
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for res in ex.map(scan_one, jobs, chunksize=2):
            done += 1
            d = meta[res["path"]]
            y = int(d["year"])
            s = per_year[y]
            s["issues"] += 1
            if res.get("error"):
                s["errors"] += 1
                continue
            s["tokens"] += res["tokens"]
            if res["tokens"] >= 10:
                s["issues_with_ids"] += 1
            for n, (code, pg) in res["got"].items():
                if n not in hits[y]:
                    hits[y][n] = {"code": code, "page_idx": pg,
                                  "url_id": str(d["url_id"]),
                                  "issue_no": d.get("issue_no"),
                                  "date": d.get("date"),
                                  "sha256": d["sha256"]}
            if done % 200 == 0:
                print(f"[{done}/{len(jobs)}] read", flush=True)

    # a year is "answered" only if every held issue of it printed ids
    answered = {y for y, s in per_year.items()
                if s["issues"] and s["issues_with_ids"] == s["issues"]}
    print(f"years with every held issue printing ids: {sorted(answered)}",
          flush=True)

    landed = defaultdict(int)
    not_listed = defaultdict(int)
    left_open = defaultdict(int)
    changed = 0
    for r in rows:
        if r.get("status") != "open":
            continue
        y, n = int(r["year"]), int(r["number"])
        if not (lo <= y <= hi):
            continue
        ev = hits.get(y, {}).get(n)
        if ev:
            r.update(status="closed", verdict="landed", evidence=ev,
                     closed_by=CLOSED_BY)
            landed[y] += 1
            changed += 1
        elif y in answered:
            r.update(status="closed",
                     verdict=("not listed by the source (every held issue of "
                              "the year prints its notice ids and none carries "
                              "this number)"),
                     evidence={"year": y,
                               "issues_read": per_year[y]["issues"],
                               "notice_ids_seen": per_year[y]["tokens"]},
                     closed_by=CLOSED_BY)
            not_listed[y] += 1
            changed += 1
        else:
            left_open[y] += 1

    print("year  asked landed not_listed left_open  issues issues_with_ids tokens")
    for y in sorted(per_year):
        s = per_year[y]
        asked = len(wanted[y])
        print(f"{y}  {asked:5d} {landed.get(y,0):6d} {not_listed.get(y,0):10d} "
              f"{left_open.get(y,0):9d}  {s['issues']:6d} {s['issues_with_ids']:15d} "
              f"{s['tokens']:6d}")
    print(f"TOTAL landed {sum(landed.values())} "
          f"not_listed {sum(not_listed.values())} "
          f"left_open {sum(left_open.values())} (closed this run {changed})")

    if a.write and changed:
        shutil.copy2(STATE, STATE + ".bak-before-noticeids")
        fd, tmp = tempfile.mkstemp(dir=RUNTIME, prefix=".gaznum-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
        os.replace(tmp, STATE)
        print(f"state written: {STATE}")
    else:
        print("dry run: state not written (pass --write)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
