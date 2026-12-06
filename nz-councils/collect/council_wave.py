#!/usr/bin/env python3
"""Council-meetings backfill wave driver (Tier 1, Resolve tenants).

Rotates through the registered Resolve tenants, walking each council's
platform archive in 365-day windows via collect/collect_resolve.py, paced to
the STORAGE-BOUNDED daily intake (the 14-day receipt window bounds our
steady-state footprint to ~15 days of intake, so the daily byte budget is
(free_disk - reserve) / 15). One connection at a time per host (the collector
throttles itself at 2 s); windows with no meetings cost one list call.

State: state/wave_state.json  {"cursors": {council: "YYYY-MM-DD"}, "night": N}
Gaps:   gaps/<council>.jsonl (written by the collector, retryable rows)

Usage: python3 collect/council_wave.py [max_minutes]   (default 65)
Quiet-when-idle: one summary line only when rows landed or a failure.
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(ROOT, "registry", "platforms.json")
STATE = os.path.join(ROOT, "state", "wave_state.json")
SPEND = os.path.join(ROOT, "state", "daily_spend.json")
DATA = os.path.join(ROOT, "data")
COLLECT = os.path.join(ROOT, "collect", "collect_resolve.py")
WINDOW_DAYS = 365
START = "2010-01-01"
RESERVE_BYTES = 15 * 1024 ** 3
WINDOW_DIVISOR = 15  # receipt lag (~1d) + 14-day window


def spent_today(today):
    """Bytes already spent today by ANY council lane (shared daily pace)."""
    try:
        d = json.load(open(SPEND))
    except Exception:
        return 0
    return d.get("bytes", 0) if d.get("date") == str(today) else 0


def record_spend(today, gained):
    d = {"date": str(today), "bytes": spent_today(today) + max(0, gained)}
    tmp = SPEND + ".tmp"
    json.dump(d, open(tmp, "w"))
    os.replace(tmp, SPEND)


def manifest_bytes(council):
    path = os.path.join(DATA, council, "manifest.jsonl")
    total = 0
    if not os.path.exists(path):
        return 0
    with open(path) as f:
        for line in f:
            try:
                row = json.loads(line)
            except Exception:
                continue
            total += (row.get("capture") or {}).get("bytes") or 0
    return total


def main():
    max_minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 65.0
    t0 = time.time()
    today = dt.date.today()

    reg = json.load(open(REGISTRY))
    tenants = [(r["id"], r["resolve"]) for r in reg if r.get("resolve")]
    if not tenants:
        print("council wave: no Resolve tenants in registry")
        return 1

    state = {"cursors": {}, "night": 0}
    if os.path.exists(STATE):
        state = json.load(open(STATE))
    cursors = state.setdefault("cursors", {})

    free = shutil.disk_usage(ROOT).free
    already = spent_today(today)
    budget = max(1024 ** 3, (free - RESERVE_BYTES) // WINDOW_DIVISOR - already)
    print("council wave night %d: free %.1f GB, daily byte budget %.2f GB, %d resolve tenants"
          % (state["night"] + 1, free / 1024 ** 3, budget / 1024 ** 3, len(tenants)))

    landed_nights = 0
    spent = 0
    failures = []
    # rotate: start after where the last night stopped
    order = [c for c, _ in tenants]
    start_idx = state.get("index", 0) % len(order)
    idx = start_idx
    while True:
        if time.time() - t0 > max_minutes * 60:
            break
        if spent >= budget:
            break
        cid = order[idx % len(order)]
        tenant = dict(tenants)[cid]
        idx += 1
        since = cursors.get(cid, START)
        until = str(min(today, dt.date.fromisoformat(since) + dt.timedelta(days=WINDOW_DAYS)))
        before = manifest_bytes(cid)
        # bound the window: per-window doc cap from the REMAINING byte
        # budget (~3 MB/doc estimate) so one fat window cannot overshoot the
        # storage-bounded daily pace, and a subprocess timeout so one window
        # cannot eat the tick
        remaining = max(0, budget - spent)
        max_docs = max(10, remaining // (3 * 1024 ** 2))
        try:
            p = subprocess.run(
                [sys.executable, COLLECT, "--tenant", tenant, "--council", cid,
                 "--since", since, "--until", until, "--kinds", "agenda,minutes,packet",
                 "--max-docs", str(max_docs)],
                capture_output=True, text=True, timeout=2400)
        except Exception as e:  # noqa: BLE001
            failures.append("%s: %r" % (cid, e))
            continue
        if p.returncode != 0:
            failures.append("%s exit %d: %s" % (cid, p.returncode, (p.stderr or p.stdout)[-200:]))
            continue
        after = manifest_bytes(cid)
        gained = after - before
        spent += max(0, gained)
        record_spend(today, gained)
        landed_nights += 1 if gained else 0
        # advance the cursor only when the window was fully walked
        if until >= str(today):
            cursors[cid] = str(today)
        else:
            cursors[cid] = str(dt.date.fromisoformat(until) + dt.timedelta(days=1))
        if idx % len(order) == start_idx and gained == 0 and spent == 0:
            break  # full rotation with nothing new: idle
        if idx - start_idx >= len(order) and spent == 0:
            break

    state["night"] = state.get("night", 0) + 1
    state["index"] = idx % len(order)
    tmp = STATE + ".tmp"
    json.dump(state, open(tmp, "w"), indent=1)
    os.replace(tmp, STATE)

    if failures or landed_nights:
        print("council wave: %d councils touched, %.2f GB landed, %d failures%s; next index %d"
              % (landed_nights, spent / 1024 ** 3, len(failures),
                 (" -> " + " | ".join(failures[:3])) if failures else "",
                 state["index"]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
