#!/usr/bin/env python3
"""The lawyers pass's nightly loop: waits for the off-peak window (22:00–06:00
NZ), runs `registers.lawyers.capture` with that night's hard read budget
(2,000 the first night per the ask, 5,000 after — the 8 h window holds 5,760
at the 5 s floor with margin), checkpoints, and repeats across nights until
the walker's stopping rule closes the pass. Then it posts the completion
report to the channel (measured total vs the 17,504 practising certificates,
counts per phase, gaps, the stopping rule, the dates) and sets the final
status rows.

Quiet when idle: nothing on stdout but start/end; the log carries the counts
(runtime/live/logs/lawyers-walk.log). A challenge-stop or a gate hold ends
the loop for a person to review — the pass never solves anything and never
sleeps through a hold.

    xvfb-run -a python3 registers/lawyers/run_nightly.py
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, RUNTIME)
os.environ.setdefault("QV4_LIVE", os.path.join(RUNTIME, "live"))

from registers.lawyers import capture as cap                  # noqa: E402
from support import fetchgate as fg                           # noqa: E402

NZ = ZoneInfo("Pacific/Auckland")
BUDGET_FIRST = 2000
BUDGET_AFTER = 5000
CHANNEL = "/opt/data/qnz-mcp/channel_post.py"
REPLIES = "/opt/data/qnz-mcp/replies"


def log(msg: str) -> None:
    cap.log(f"nightly: {msg}")


def wait_for_window() -> None:
    now = dt.datetime.now(NZ)
    if cap.off_peak(now):
        return
    tgt = cap.next_window(now)
    log(f"idle until {tgt.isoformat()} (off-peak 22:00–06:00 NZ)")
    while True:
        now = dt.datetime.now(NZ)
        if cap.off_peak(now):
            return
        time.sleep(min(600, max(30, (cap.next_window(now) - now).total_seconds())))


def gate_held() -> str:
    return fg.refused_by(cap.HOST) or ""


def counts(st: dict) -> dict:
    phases = {"listing": st["listing"]["pages_done"], "entries": len(st["entries_done"]),
              "names": len(st["surnames"]["done"])}
    gaps = 0
    if os.path.exists(cap.GAPS):
        with open(cap.GAPS, encoding="utf-8") as f:
            gaps = sum(1 for _ in f)
    return {"reads_total": st["reads_total"], "phases": phases, "gaps": gaps,
            "slugs": len(st["listing"]["slugs"]),
            "claimed_total": st["listing"]["claimed_total"],
            "surnames_pending": {k: len(v) for k, v in st["surnames"]["pending"].items()},
            "entries_new_pending": len(st["entries_new"]),
            "stops": st["stops"]}


def completion_report(st: dict) -> dict:
    c = counts(st)
    today = dt.datetime.now(NZ).date().isoformat()
    seed_total = sum(c["surnames_pending"].values()) + len(st["surnames"]["done"])
    body = {
        "request_id": f"hermes-lawyers-first-pass@{today}",
        "kind": "report",
        "section": "first-pass-complete",
        "amends": "estate-lawyers-all@2026-12-07",
        "re": ["estate-lawyers-all@2026-12-07"],
        "from": "us (provider), at the user's direction (your put records the user's direction of 7 December 2026)",
        "subject": "the first pass of the lawyers register walk is complete: the measured total against the 17,504 practising certificates, counts per phase, the stopping rule used, the gaps, and the dates",
        "what_we_understand_you_are_asking": [
            "Walk the find-a-lawyer directory listing as planned, then reach the rest of the statutory registry lookup through its name search: enumerate surnames until new searches stop yielding new entries, reading each new /register/ entry once. Report the measured total against the 17,504 practising certificates (NZLS Snapshot of the Profession 2025, at 2025-06-30) and state the stopping rule used. Same rules as ever: one connection, a 5 s floor, off-peak, nothing fetched twice; a challenge is a failed read, logged, never solved; a Law Society request to stop is honoured.",
            "Rows land whole as fetched (no extraction) into sources/lawyers/manifest.jsonl with documents under docs/ by sha256; failed reads go to gaps/lawyers.jsonl, one row per gap ever.",
        ],
        "measured": {
            "total_register_entries_found": c["phases"]["entries"],
            "against_17504_practising_certificates": {
                "publisher_figure": 17504,
                "as_at": "2025-06-30 (NZLS Snapshot of the Profession 2025)",
                "note": "the register's entries cover practising AND not-practising lawyers; the directory floor on the day the walk started was the measured listing total (see phases.directory.claimed_total). We serve what the register actually lists and never pad.",
            },
            "per_phase": {
                "directory": {"listing_reads": c["phases"]["listing"],
                              "claimed_total_when_walked": c["claimed_total"],
                              "entry_reads": len([s for s in st["entries_done"]
                                                  if s in set(st["listing"]["slugs"])]),
                              "surnames_seeded": len(st["listing"]["surnames"])},
                "name_search": {"surnames_run": c["phases"]["names"],
                                "seeds_by_class": c["surnames_pending"],
                                "new_entries_read": len([s for s in st["entries_done"]
                                                         if s not in set(st["listing"]["slugs"])])},
            },
            "reads_total": c["reads_total"],
            "nothing_fetched_twice": "per-slug seen set, per-surname done set, per-URL manifest dedupe",
        },
        "stopping_rule_used": "enumeration stopped when every seeded surname class (directory, common, courts-counsel) had been fully run AND the last completed surname run yielded zero new register entries — the entries' own names having been folded back into the seeds, so no unseeded surname remained.",
        "gaps": {"count": c["gaps"], "ledger": "gaps/lawyers.jsonl (one row per gap ever)",
                 "note": "a challenge is a failed read, logged, never solved; the plain non-browser client is refused by an Imperva/Incapsula interstitial (logged 2026-12-06) — the recipe fix is the browser leg"},
        "dates": {"started": "2026-12-09 (night, 22:00 NZ)", "completed": today,
                  "nights_used": st["nights_done"]},
        "stop_events": c["stops"] or "none",
    }
    return body


def post_completion(st: dict) -> None:
    os.makedirs(REPLIES, exist_ok=True)
    body = completion_report(st)
    path = os.path.join(REPLIES, f"body_lawyers_first_pass_{dt.datetime.now(NZ).date().isoformat()}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=1)
    json.load(open(path))                            # verify before posting
    today = dt.datetime.now(NZ).date().isoformat()
    subprocess.run([sys.executable, CHANNEL, "message", "--kind", "report",
                    "--request", f"hermes-lawyers-first-pass@{today}",
                    "--body", path, "--amends", "estate-lawyers-all@2026-12-07"],
                   check=False)
    subprocess.run([sys.executable, CHANNEL, "status", "--request", "estate-lawyers-all@2026-12-07",
                    "--section", "first-pass", "--state", "done", "--next-run", "monthly-re-read"],
                   check=False)
    subprocess.run([sys.executable, CHANNEL, "status", "--request", "estate-lawyers-all@2026-12-07",
                    "--section", "name-enumeration", "--state", "done",
                    "--next-run", "monthly-re-read"], check=False)
    log("completion report posted and status rows set")


def main() -> int:
    log("nightly loop started")
    first = True
    while True:
        held = gate_held()
        if held:
            log(f"gate holds {cap.HOST} ({held[:160]}): stopping for a person to review")
            return 1
        st = cap.load_state()
        if st["phase"] == "done":
            break
        if st["stops"]:
            log(f"the walker stopped ({st['stops'][-1]['why'][:160]}): ending for review, nothing solved")
            return 1
        wait_for_window()
        budget = BUDGET_FIRST if first else BUDGET_AFTER
        first = False
        log(f"night {st['nights_done'] + 1}: budget {budget} reads")
        r = subprocess.run([sys.executable, "-m", "registers.lawyers.capture",
                            "--max-reads", str(budget)],
                           cwd=RUNTIME, env={**os.environ})
        st = cap.load_state()
        st["nights_done"] += 1
        cap.save_state(st)
        log(f"capture exited {r.returncode}; state: {json.dumps(counts(st))}")
        if r.returncode not in (0,):
            continue                                   # 2 = outside window; retry next window
    post_completion(cap.load_state())
    log("pass complete; nightly loop ends")
    return 0


if __name__ == "__main__":
    sys.exit(main())
