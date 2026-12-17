#!/usr/bin/env python3
"""Council-meetings backfill wave driver — THREE lanes, shared daily budget.

Lane 1  Resolve tenants   : collect/collect_resolve.py, 365-day archive walks.
Lane 2  InfoCouncil       : collect/collect_infocouncil.py, per-council year
        walks (one listing page per year covers all bodies), newest year first.
Lane 3  Bespoke sites     : collect/collect_bespoke.py, queue-driven rotation
        over the registry/discovery.jsonl candidate meeting pages; a resisting
        site is gap-rowed and moved past.

Paced to the STORAGE-BOUNDED daily intake (the 14-day receipt window bounds our
steady-state footprint to ~15 days of intake, so the daily byte budget is
(free_disk - reserve) / 15). One connection at a time per host (the collectors
throttle themselves at 2 s); every lane records its spend in the SHARED
state/daily_spend.json and subtracts what earlier lanes already spent today.

State: state/wave_state.json  {"cursors": {council: "YYYY-MM-DD"}, "night": N,
        "index": resolve rotation, "info": {cursor:{council:year},done,index},
        "bespoke": {index}}
Gaps:   gaps/<council>.jsonl (written by the collectors, retryable rows)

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
DISCOVERY = os.path.join(ROOT, "registry", "discovery.jsonl")
STATE = os.path.join(ROOT, "state", "wave_state.json")
SPEND = os.path.join(ROOT, "state", "daily_spend.json")
DATA = os.path.join(ROOT, "data")
COLLECT = os.path.join(ROOT, "collect", "collect_resolve.py")
COLLECT_INFO = os.path.join(ROOT, "collect", "collect_infocouncil.py")
COLLECT_BESPOKE = os.path.join(ROOT, "collect", "collect_bespoke.py")
YEAR_STATE = os.path.join(ROOT, "state", "years")
WINDOW_DAYS = 365
MIN_WINDOW_DAYS = 7  # timeout-halving floor: below this, gap-row and move past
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


def salvage_state():
    """Rebuild the wave state from what survived: per-council last_run.json
    window ends, the night counter from the tick log, the rotation index from
    the last summary line."""
    cursors, night, index = {}, 0, 0
    data = os.path.join(ROOT, "data")
    if os.path.isdir(data):
        for name in sorted(os.listdir(data)):
            p = os.path.join(data, name, "last_run.json")
            try:
                with open(p) as f:
                    d = json.load(f)
                end = (d.get("window") or [None, None])[1]
                if end:
                    cursors[name] = end
            except Exception:  # noqa: BLE001
                continue
    log = os.path.join(ROOT, "runtime", "council_wave.log")
    try:
        with open(log) as f:
            for line in f:
                if line.startswith("council wave night "):
                    try:
                        night = int(line.split()[3].rstrip(":"))
                    except Exception:  # noqa: BLE001
                        pass
                elif "; next index " in line:
                    try:
                        index = int(line.rsplit("next index ", 1)[1].split()[0])
                    except Exception:  # noqa: BLE001
                        pass
    except Exception:  # noqa: BLE001
        pass
    return {"cursors": cursors, "night": night, "index": index}


def record_spend(today, gained):
    d = {"date": str(today), "bytes": spent_today(today) + max(0, gained)}
    tmp = SPEND + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(d, f)
        os.replace(tmp, SPEND)
    except OSError:
        # a full disk must never empty the live file (2026-12-14: it did)
        try:
            os.remove(tmp)
        except OSError:
            pass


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


def run_collector(cmd, timeout=2400):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as e:  # noqa: BLE001
        return 1, repr(e)
    if p.returncode != 0:
        return p.returncode, ((p.stderr or "") + (p.stdout or ""))[-200:]
    return 0, ""


SAFE_SLACK_S = 300.0  # always exit this long before the scheduler's 4800s kill


def cap(t0, max_minutes, base=2400.0):
    """Deadline-aware subprocess timeout: the driver's between-items guard
    cannot stop a RUNNING collector call, so every call's timeout is capped
    to the wall time actually left minus slack (measured 2026-12-06/07: a
    window started near the end of the budget ran 2400s and the scheduler
    hard-killed the whole tick at 4800s)."""
    left = max_minutes * 60.0 - (time.time() - t0) - SAFE_SLACK_S
    return max(60.0, min(base, left))


def max_docs_for(remaining):
    return max(10, remaining // (3 * 1024 ** 2))


def info_lane(state, reg, spent, budget, t0, max_minutes, today, failures):
    """InfoCouncil lane: per-council year walks, newest year first.
    Cursor = next year to walk; a council whose cursor drops below its
    platform-stated archive floor is done and leaves the rotation."""
    st = state.setdefault("info", {"cursor": {}, "done": [], "index": 0})
    cur = st.setdefault("cursor", {})
    done = set(st.setdefault("done", []))
    lanes = [(r["id"], r["infocouncil"]) for r in reg
             if r.get("infocouncil") and r["id"] not in done]
    if not lanes:
        return 0, 0.0
    order = [c for c, _ in lanes]
    start_idx = st.get("index", 0) % len(order)
    idx = start_idx
    touched = 0
    gained_total = 0.0
    while True:
        if time.time() - t0 > max_minutes * 60 or spent[0] >= budget:
            break
        cid = order[idx % len(order)]
        idx += 1
        years_file = os.path.join(YEAR_STATE, cid + ".json")
        if not os.path.exists(years_file):
            rc, err = run_collector([sys.executable, COLLECT_INFO,
                                     "--council", cid, "--emit-years"],
                                    timeout=cap(t0, max_minutes))
            if rc != 0:
                failures.append("info %s emit-years: %s" % (cid, err))
                continue
        try:
            years = json.load(open(years_file)).get("years") or []
        except Exception:
            years = []
        if not years:
            failures.append("info %s: no archive years" % cid)
            done.add(cid)
            continue
        y = cur.get(cid) or max(years)
        if y < min(years):
            done.add(cid)
            continue
        before = manifest_bytes(cid)
        remaining = max(0, budget - spent[0])
        rc, err = run_collector(
            [sys.executable, COLLECT_INFO, "--council", cid,
             "--year", str(y), "--max-docs", str(max_docs_for(remaining))],
            timeout=cap(t0, max_minutes))
        after = manifest_bytes(cid)
        gained = max(0, after - before)
        spent[0] += gained
        record_spend(today, gained)
        touched += 1
        gained_total += gained
        if rc != 0:
            # failed read: gap rows are already in the ledger; do NOT advance
            # the year cursor (retry next night), just move to the next council
            failures.append("info %s y%d: %s" % (cid, y, err))
            continue
        if y <= min(years):
            done.add(cid)
            cur.pop(cid, None)
        else:
            cur[cid] = y - 1
        if idx - start_idx >= len(order) and gained_total == 0 and spent[0] == 0:
            break
    st["index"] = idx % max(1, len(order))
    st["done"] = sorted(done)
    return touched, gained_total


def bespoke_lane(state, reg, spent, budget, t0, max_minutes, today, failures):
    """Bespoke lane: queue-driven rotation over the discovery.jsonl bespoke
    candidates. A site that resists is gap-rowed by the collector and we move
    past; the rotation never holds on one site."""
    besp = [d["id"] for d in load_jsonl(DISCOVERY)
            if d.get("platform") == "bespoke" and d.get("candidates")
            and not any(r["id"] == d["id"] and r.get("infocouncil") for r in reg)]
    if not besp:
        return 0, 0.0
    st = state.setdefault("bespoke", {"index": 0})
    start_idx = st.get("index", 0) % len(besp)
    idx = start_idx
    touched = 0
    gained_total = 0.0
    while True:
        if time.time() - t0 > max_minutes * 60 or spent[0] >= budget:
            break
        cid = besp[idx % len(besp)]
        idx += 1
        before = manifest_bytes(cid)
        remaining = max(0, budget - spent[0])
        rc, err = run_collector(
            [sys.executable, COLLECT_BESPOKE, "--council", cid,
             "--candidates", "1", "--max-docs", str(max_docs_for(remaining))],
            timeout=cap(t0, max_minutes, 1800.0))
        after = manifest_bytes(cid)
        gained = max(0, after - before)
        spent[0] += gained
        record_spend(today, gained)
        touched += 1
        gained_total += gained
        if rc != 0:
            failures.append("bespoke %s: %s" % (cid, err))
        if idx - start_idx >= len(besp) and spent[0] == 0:
            break  # full rotation, nothing new: idle
    st["index"] = idx % len(besp)
    return touched, gained_total


def load_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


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
        try:
            state = json.load(open(STATE))
        except Exception:  # noqa: BLE001
            # 2026-12-14T17:05Z: the disk filled while this file was being
            # rewritten, leaving it zero bytes; every later tick then died on
            # this parse (rc=1). Salvage instead of crashing: keep the damaged
            # file for audit and rebuild the cursors from each council's own
            # last_run.json window end.
            shutil.copy2(STATE, STATE + ".corrupt-20261214")
            state = salvage_state()
            with open(STATE, "w") as f:
                json.dump(state, f, indent=1)
            print("council wave: state was unreadable; salvaged cursors for "
                  "%d councils, night %d" % (len(state["cursors"]), state["night"]))
    cursors = state.setdefault("cursors", {})

    free = shutil.disk_usage(ROOT).free
    already = spent_today(today)
    budget = max(1024 ** 3, (free - RESERVE_BYTES) // WINDOW_DIVISOR - already)
    n_info = sum(1 for r in reg if r.get("infocouncil"))
    n_besp = sum(1 for d in load_jsonl(DISCOVERY)
                 if d.get("platform") == "bespoke" and d.get("candidates")
                 and not any(r["id"] == d["id"] and r.get("infocouncil")
                             for r in reg))
    print("council wave night %d: free %.1f GB, daily byte budget %.2f GB, "
          "lanes: %d resolve / %d infocouncil / %d bespoke"
          % (state["night"] + 1, free / 1024 ** 3, budget / 1024 ** 3,
             len(tenants), n_info, n_besp))

    landed_nights = 0
    spent = [0]
    failures = []
    # rotate: start after where the last night stopped
    order = [c for c, _ in tenants]
    start_idx = state.get("index", 0) % len(order)
    idx = start_idx
    while True:
        if time.time() - t0 > max_minutes * 60:
            break
        if spent[0] >= budget:
            break
        cid = order[idx % len(order)]
        tenant = dict(tenants)[cid]
        idx += 1
        since = cursors.get(cid, START)
        shrink = state.get("shrink", {}).get(cid)
        if shrink:
            until = shrink  # a timed-out window halved to its first half
        else:
            until = str(min(today, dt.date.fromisoformat(since) + dt.timedelta(days=WINDOW_DAYS)))
        before = manifest_bytes(cid)
        # bound the window: per-window doc cap from the REMAINING byte
        # budget (~3 MB/doc estimate) so one fat window cannot overshoot the
        # storage-bounded daily pace, and a subprocess timeout so one window
        # cannot eat the tick
        remaining = max(0, budget - spent[0])
        max_docs = max(10, remaining // (3 * 1024 ** 2))
        try:
            p = subprocess.run(
                [sys.executable, COLLECT, "--tenant", tenant, "--council", cid,
                 "--since", since, "--until", until, "--kinds", "agenda,minutes,packet",
                 "--max-docs", str(max_docs)],
                capture_output=True, text=True, timeout=cap(t0, max_minutes))
        except subprocess.TimeoutExpired:
            # A window that cannot finish in the per-run time budget is
            # HALVED and its first half retried next rotation (the tail is
            # covered by later cursor windows; held rows are skipped by the
            # collector's seen-set, so nothing is re-fetched). At the floor,
            # gap-row the window and move past. Never retry it unchanged.
            span = (dt.date.fromisoformat(until) - dt.date.fromisoformat(since)).days
            if span > MIN_WINDOW_DAYS:
                mid = str(dt.date.fromisoformat(since) + dt.timedelta(days=span // 2))
                state.setdefault("shrink", {})[cid] = mid
                failures.append("%s: window %s..%s timed out, halved to %s..%s"
                                % (cid, since, until, since, mid))
            else:
                state.setdefault("shrink", {}).pop(cid, None)
                gap = os.path.join(ROOT, "gaps", cid + ".jsonl")
                with open(gap, "a") as g:
                    g.write(json.dumps({
                        "source": tenant, "url": "%s..%s" % (since, until),
                        "reason": "wave window timed out at %d-day floor" % MIN_WINDOW_DAYS,
                        "status": "failed",
                        "at": dt.datetime.now(dt.timezone.utc)
                        .replace(microsecond=0).isoformat(),
                        "listing": "council-wave window", "kind": "window"}) + "\n")
                cursors[cid] = str(dt.date.fromisoformat(until) + dt.timedelta(days=1))
                failures.append("%s: window %s..%s timed out at floor, gap-rowed and moved past"
                                % (cid, since, until))
            continue
        except Exception as e:  # noqa: BLE001
            failures.append("%s: %r" % (cid, e))
            continue
        if p.returncode not in (0, 3):
            failures.append("%s exit %d: %s" % (cid, p.returncode, (p.stderr or p.stdout)[-200:]))
            continue
        after = manifest_bytes(cid)
        gained = after - before
        spent[0] += max(0, gained)
        record_spend(today, gained)
        landed_nights += 1 if gained else 0
        if p.returncode == 3:
            # walk truncated at --max-docs: the cursor does NOT advance — the
            # window re-walks next rotation and the seen-set skips held rows,
            # so the tail lands across nights without ever re-fetching
            state["capped_windows"] = state.get("capped_windows", 0) + 1
            continue
        state.setdefault("shrink", {}).pop(cid, None)
        # advance the cursor only when the window was fully walked (rc 0)
        if until >= str(today):
            cursors[cid] = str(today)
        else:
            cursors[cid] = str(dt.date.fromisoformat(until) + dt.timedelta(days=1))
        if idx % len(order) == start_idx and gained == 0 and spent[0] == 0:
            break  # full rotation with nothing new: idle
        if idx - start_idx >= len(order) and spent[0] == 0:
            break

    # Lane 2: InfoCouncil tenants (per-council year walks).
    resolve_spent = spent[0]
    info_touched, info_gained = info_lane(state, reg, spent, budget, t0,
                                          max_minutes, today, failures)
    # Lane 3: bespoke council sites (queue-driven, gap-and-move-past).
    besp_touched, besp_gained = bespoke_lane(state, reg, spent, budget, t0,
                                             max_minutes, today, failures)

    state["night"] = state.get("night", 0) + 1
    state["index"] = idx % len(order)
    tmp = STATE + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(state, f, indent=1)
        os.replace(tmp, STATE)
    except OSError:
        # keep the previous good state rather than replacing it with a
        # zero-byte file (the 2026-12-14 disk-full corruption)
        try:
            os.remove(tmp)
        except OSError:
            pass
        print("council wave: state not saved (disk full); previous state kept")

    if failures or landed_nights or info_touched or besp_touched:
        print("council wave: resolve %d/%.2f GB, infocouncil %d/%.2f GB, "
              "bespoke %d/%.2f GB (total %.2f GB), %d failures%s; next index %d"
              % (landed_nights, resolve_spent / 1024 ** 3,
                 info_touched, info_gained / 1024 ** 3,
                 besp_touched, besp_gained / 1024 ** 3,
                 spent[0] / 1024 ** 3,
                 len(failures),
                 (" -> " + " | ".join(failures[:3])) if failures else "",
                 state["index"]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
