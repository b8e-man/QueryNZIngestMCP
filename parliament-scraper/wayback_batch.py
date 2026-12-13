#!/usr/bin/env python3
"""Parliament Wayback batch runner — drains wayback_queue.jsonl via the
proven ingest pipeline (challenge-stub filtering, gzip-aware, raw bodies).

Ingest identity is (page ADDRESS, capture TIMESTAMP) — since 2026-12-11, not
the address alone. A queue row's `latest_ts` names the capture it claims; a
row is done when that capture ts (or a newer one) is held, or was already
examined and found not landable, or is gap-ledgered. A NEW capture of a held
address therefore lands as an append-only correction (updated reading:
`updated_at` moves, arrival position unchanged, seq never renumbered).

Queue rows are worked NEWEST-FIRST (largest latest_ts first). Eligibility
evidence (all read fresh each run):
  data/wayback_docs/documents.jsonl — ok rows = held ts; any row = examined ts
  data/wayback_docs/manifest.jsonl  — recheck rows (checked_ts + latest_seen),
                                      attempt rows (throttled, capped at 2)
  estate gap ledger                 — (url, latest_ts) failed reads, once

Held addresses go through ingest_wayback_docs.reingest (bounded re-walk that
never refetches a held/examined capture); addresses never held go through the
legacy first-ingest path. Time-budgeted for the 120s cron-kill window.
Silent on success; stderr + exit 1 on repeated failure.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ingest_wayback_docs import ingest, reingest, OUT, BudgetExceeded  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
QUEUE_F = os.path.join(BASE, "wayback_queue.jsonl")
MANIFEST_F = os.path.join(OUT, "manifest.jsonl")
DOCS_F = os.path.join(OUT, "documents.jsonl")
GAP_F = "/opt/data/querynz-estate/gaps/parliament-wayback.jsonl"
ATTEMPT_CAP = 2


def load_evidence():
    held = {}      # url -> {ts} landed ok
    examined = {}  # url -> {ts} ever attempted per the documents rows
    seen_max = {}  # url -> newest capture ts known examined-or-held
    attempts = {}  # url -> count of manifest attempt (throttle) rows
    if os.path.exists(DOCS_F):
        with open(DOCS_F) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                u, ts = r.get("url"), r.get("ts")
                if not u or not ts:
                    continue
                examined.setdefault(u, set()).add(ts)
                if r.get("status") == "ok":
                    held.setdefault(u, set()).add(ts)
    if os.path.exists(MANIFEST_F):
        with open(MANIFEST_F) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                u = r.get("url")
                if not u:
                    continue
                kind = r.get("kind")
                if kind == "attempt":
                    attempts[u] = attempts.get(u, 0) + 1
                elif kind == "recheck":
                    for ts in (r.get("checked_ts") or []):
                        examined.setdefault(u, set()).add(ts)
                    ls = r.get("latest_seen") or ""
                    if ls and ls > seen_max.get(u, ""):
                        seen_max[u] = ls
                elif kind == "doc" and r.get("saved_ts"):
                    seen_max[u] = max(seen_max.get(u, ""), r["saved_ts"])
    for u, ts in held.items():
        seen_max[u] = max(seen_max.get(u, ""), max(ts))
    for u, ts in examined.items():
        seen_max[u] = max(seen_max.get(u, ""), max(ts))
    return held, seen_max, attempts


def load_gaps():
    """(url, latest_ts) pairs already failed once and moved past."""
    out = set()
    if os.path.exists(GAP_F):
        with open(GAP_F) as f:
            for line in f:
                try:
                    r = json.loads(line)
                    out.add((r.get("url"), r.get("latest_ts")))
                except Exception:
                    pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--time-budget", type=int, default=95)
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()

    held, seen_max, attempts = load_evidence()
    gaps = load_gaps()

    # one row per address (newest latest_ts wins), worked newest-first
    queue = {}
    if os.path.exists(QUEUE_F):
        with open(QUEUE_F) as f:
            for line in f:
                try:
                    r = json.loads(line)
                    u, ts = r.get("url"), r.get("latest_ts") or ""
                    if u and ts and ts > queue.get(u, ("", ""))[1]:
                        queue[u] = (u, ts)
                    elif u and u not in queue:
                        queue[u] = (u, ts)
                except Exception:
                    pass
    batch = [(u, ts) for u, ts in queue.values()
             if (u, ts) not in gaps
             and ts not in held.get(u, ())
             and ts > seen_max.get(u, "")
             and attempts.get(u, 0) < ATTEMPT_CAP]
    batch.sort(key=lambda p: p[1], reverse=True)   # NEWEST-FIRST
    if not batch:
        sys.exit(0)

    batch = batch[:args.limit]
    deadline = time.time() + args.time_budget
    processed = 0
    gen_fail = 0
    from concurrent.futures import ThreadPoolExecutor, as_completed
    ex = ThreadPoolExecutor(max_workers=args.workers)
    try:
        i = 0
        while i < len(batch):
            remaining = deadline - time.time()
            if remaining <= 2:
                break
            wave = batch[i:i + args.workers]
            i += args.workers
            futs = {}
            for u, ts in wave:
                if u in held:      # held address: bounded re-walk for a
                    futs[ex.submit(reingest, u, deadline=deadline,   # newer capture
                                   held_ts=held[u])] = u
                else:              # never held: legacy first-ingest
                    futs[ex.submit(ingest, [u], deadline=deadline,
                                   final_attempt=attempts.get(u, 0) >= 1)] = u
            try:
                for fut in as_completed(futs, timeout=max(2, remaining)):
                    try:
                        fut.result()
                        processed += 1
                    except BudgetExceeded:
                        break     # budget gone mid-wave; resume next tick
                    except Exception:
                        gen_fail += 1   # genuine doc failure; URL retries capped
            except TimeoutError:
                break
    finally:
        ex.shutdown(wait=False, cancel_futures=True)

    if gen_fail >= 3:
        print(f"wayback batch: {gen_fail} docs failed after retries", file=sys.stderr)
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
