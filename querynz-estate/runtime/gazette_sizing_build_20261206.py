#!/usr/bin/env python3
"""Build-order step 1 product (estate-gazette-gaps@2026-12-03; build order
hermes-gazette-build@2026-12-06): the sizing walk.

The live Gazette host answered our first read with an HTTP 403 block
(2026-12-06T09:02:43Z, gap-rowed, host held by the fetch gate, never got
past - the consumer's own standing rule). Ruling 141: a hold means find
another way, not retry. The Gazette's own issues index page
(gazette.govt.nz/issues, a 25 MB server-rendered listing of every issue),
as the Internet Archive holds it (snapshots 2025-01-18 and 2026-07-23, both
listing exactly the same 3,011 issue-PDF links), gives the issue count per
year. Written from /tmp/gaz_issues_rows.json (parsed rows) and the ask body.

Outputs:
  runtime/gazette_issues_queue.jsonl   - the 3,011-issue wave queue
  runtime/gazette_numbers_state.json   - the 3,955 missing numbers, open
  runtime/gazette_sizing_20261206.json - the sizing product
"""
import json
import re
from collections import defaultdict

RUNTIME = "/opt/data/querynz-estate/runtime"
ASK = ("/opt/data/qnz-mcp/channel/bodies/"
       "545fc6bf3e3b64a562e8cf18ea8a2fa5da26ae529f74d0a724291652fc195f47")

agg = json.load(open("/tmp/gaz_issues_by_year_20261206.json"))
rows = [r for y in sorted(agg) for r in agg[y]["rows"]]
assert all("url_id" in r for r in rows)
ask = json.load(open(ASK))


def expand(s):
    out = []
    for part in s.split(","):
        part = part.strip()
        if "-" in part and not part.startswith("-"):
            a, b = part.split("-")
            try:
                out.extend(range(int(a), int(b) + 1))
                continue
            except ValueError:
                pass
        try:
            out.append(int(part))
        except ValueError:
            pass
    return out


missing = {y: sorted(set(expand(s)))
           for y, s in ask["missing"]["by_year"].items()}
for y in missing:
    missing[y] = [n for n in missing[y] if not isinstance(n, str)]

# --- issue queue (wave 1): every issue the Gazette's own index lists
queue = []
by_year_issues = defaultdict(list)
for r in sorted(rows, key=lambda r: int(r["url_id"])):
    date = r["date"] or ""
    ym = re.search(r"((?:19|20)\d\d)", date)
    year = ym.group(1) if ym else None
    rec = {
        "url_id": r["url_id"],
        "issue_no": r["issue_no"],
        "no_in_year": r["no"],
        "date": date,
        "year": year,
        "url": "https://gazette.govt.nz/issues/" + r["url_id"],
        "status": "queued",
    }
    queue.append(rec)
    if year:
        by_year_issues[year].append(rec)

# --- number state (wave 2): the consumer's list, all open, nothing fetched
num_state = []
for y in sorted(missing):
    for n in missing[y]:
        num_state.append({"year": int(y), "number": n,
                          "status": "open", "verdict": None,
                          "evidence": None, "closed_by": None})

sizing_issues = {}
for y in sorted(by_year_issues):
    rs = by_year_issues[y]
    nos = sorted(r["no_in_year"] for r in rs if r["no_in_year"] is not None)
    sizing_issues[y] = {
        "issues_listed": len(rs),
        "highest_issue_no": nos[-1] if nos else None,
        "issue_nos_not_listed": sorted(
            set(range(1, nos[-1] + 1)) - set(nos)) if nos else [],
    }

sizing = {
    "request_id": "hermes-gazette-build@2026-12-06",
    "re": ["estate-gazette-gaps@2026-12-03"],
    "measured_at": "2026-12-06T09:00:00Z/2026-12-06T10:30:00Z",
    "method": ("the Gazette's own issues index page (gazette.govt.nz/issues), "
               "read as the Internet Archive holds it - snapshots 2025-01-18 "
               "and 2026-07-23, both 200 and both listing the same 3,011 "
               "issue-PDF links. The live host answered our first read of "
               "2026-12-06 with an HTTP 403 block: a failed read, gap-rowed "
               "(gaps/gazette-notices.jsonl), the host held by the fetch gate "
               "until a person clears it, never got past."),
    "issues_per_year": sizing_issues,
    "issues_total_listed": len(queue),
    "issues_after_2017": 0,
    "issues_note": ("the Gazette's own index lists no issue after 2017 "
                    "(No. 107, 2017) - the Gazette has been electronic-only "
                    "since; for 2018 to now there are no issue PDFs and the "
                    "per-number page path is the only path."),
    "missing_numbers_per_year": {
        y: {"asked": len(missing[y]), "runs": len(ask["missing"]["by_year"][y].split(",")),
            "highest_missing_n": max(missing[y]) if missing[y] else 0}
        for y in sorted(missing)},
    "missing_numbers_total": sum(len(v) for v in missing.values()),
    "connection_budget": {
        "floor_s_per_read": 5,
        "one_request_at_a_time": True,
        "off_peak": "22:00-07:00 NZDT",
        "issue_wave_reads": len(queue),
        "issue_wave_nights_at_200_per_night": (len(queue) + 199) // 200,
        "issue_wave_pacing_hours_total": round(len(queue) * 5 / 3600, 1),
        "per_number_wave_reads_2018_plus": sum(
            len(missing[y]) for y in missing if int(y) >= 2018),
        "per_number_wave_reads_2000_2017_only_where_issues_do_not_close":
            "unknown until the issue wave lands and matches locally; at most "
            + sum(len(missing[y]) for y in missing if int(y) <= 2017).__str__()
            + " (the 2000-2017 asked numbers)",
        "per_number_wave_nights_at_200_per_night_worst_case":
            (sum(len(v) for v in missing.values()) + 199) // 200,
        "listing_reads_used_for_sizing": 2,
        "failed_reads": [
            {"host": "gazette.govt.nz", "url": "https://gazette.govt.nz/",
             "at": "2026-12-06T09:02:43+00:00", "what": "HTTP 403 block, 0 bytes",
             "disposition": "failed read, logged, host held, never got past"},
        ],
    },
    "first_copies": ("the wave collectors are wired nightly (issue wave, then "
                     "per-number wave); both refuse to fire while the host is "
                     "held. First copies land the first night the hold is "
                     "cleared by a person - on the committed dates if cleared "
                     "by 2026-12-08."),
}

with open(RUNTIME + "/gazette_issues_queue.jsonl", "w") as f:
    for r in queue:
        f.write(json.dumps(r) + "\n")
with open(RUNTIME + "/gazette_numbers_state.json", "w") as f:
    json.dump({"numbers": num_state,
               "note": "matched locally against what lands before any fetch"},
              f)
with open(RUNTIME + "/gazette_sizing_20261206.json", "w") as f:
    json.dump(sizing, f, indent=1)
print("queue:", len(queue), "numbers:", len(num_state))
print(json.dumps(sizing["connection_budget"], indent=1))
