#!/usr/bin/env python3
"""Ship: after_seq / max_seq / withdrawal-events live on qnz-mcp (2026-12-05).

The cursor fix the estate consumer is holding receipts for
(estate-retention-cursor@2026-12-05): records() takes after_seq, corpora()
reports max_seq, changes() reports withdrawals (withdrawn_at +
withdrawn_reason). Zero-drift ship proof: per-corpus schema_hash + record
counts over JSON-RPC before the kill, re-diffed after the reload — zero
schema drift, nothing shrank (live appends may grow counts).

Abort-proof: every step appends to ship_after_seq_20261205.log and the
baseline/proof JSONs are written as they complete, so an abort leaves an
audit. Kill by explicit PID from a /proc cmdline scan (never pgrep: the
terminal wrapper's own argv matches the service path).
"""
import json
import os
import signal
import subprocess
import time

BASE = "/opt/data/qnz-mcp"
LOG = os.path.join(BASE, "ship_after_seq_20261205.log")
BASELINE = os.path.join(BASE, "ship_baseline_20261205.json")
PROOF = os.path.join(BASE, "ship_proof_20261205.json")
PY = os.path.join(BASE, ".venv", "bin", "python")
SERVER = os.path.join(BASE, "server.py")
import sys
sys.path.insert(0, BASE)
import ship_lib  # noqa: E402  (rpc/session/call/health — URL built with chr())

EXPECT_WITHDRAWN = 42   # estate-councillor_interests backfill rows


def log(msg):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg
    with open(LOG, "a") as f:
        f.write(line + "\n")
    print(line, flush=True)


def snapshot(sid):
    cx = ship_lib.call("corpora", {}, sid, 40)
    rows = {}
    for c in cx.get("corpora", []):
        rows[c["name"]] = {"records": c.get("records"),
                           "ingest_cursor": c.get("ingest_cursor"),
                           "schema_hash": (c.get("schema") or {}).get("schema_hash")}
    return rows


def find_server_pid():
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % p, "rb") as f:
                args = f.read().split(b"\0")
        except OSError:
            continue
        if args and args[-2:-1] and args[-2].decode("utf-8", "replace") == SERVER \
                and args[0].decode("utf-8", "replace").endswith("python"):
            return int(p)
    return None


def backfill_withdrawn():
    """The 2026-11-25 councillor-interests quarantine (42 rows) predates the
    withdrawal ledger. Its rows carry quarantined_at + withdrawn_reason, and
    every id resolves to a sidecar seq — transcribe once so changes() can
    tell those deletions from never-served holes. Idempotent."""
    path = os.path.join(BASE, "state", "estate-councillor_interests.withdrawn.jsonl")
    if os.path.exists(path):
        log("backfill: ledger exists, leaving as-is")
        return 0
    q = ("/opt/data/querynz-estate/sources/councillor_interests/"
         "manifest-quarantine-2026-11-25.jsonl")
    side = {}
    with open(os.path.join(BASE, "state", "estate-councillor_interests.jsonl")) as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                side[str(r["id"])] = r["seq"]
    n = 0
    with open(path, "w") as out, open(q) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            rid = str(r.get("sha256"))
            if rid not in side:
                continue
            out.write(json.dumps({
                "id": rid, "seq": side[rid],
                "withdrawn_at": r.get("quarantined_at"),
                "withdrawn_reason": r.get("withdrawn_reason")}) + "\n")
            n += 1
    log("backfill: %d quarantine rows -> withdrawal ledger" % n)
    return n


def main():
    log("ship start")
    sid = ship_lib.session("ship-after-seq")
    base_rows = snapshot(sid)
    tools, _ = ship_lib.rpc({"jsonrpc": "2.0", "id": 30, "method": "tools/list"}, sid)
    tprops = {}
    for t in tools.get("result", {}).get("tools", []):
        tprops[t["name"]] = sorted(
            ((t.get("inputSchema") or {}).get("properties") or {}).keys())
    base_tools = tprops
    with open(BASELINE, "w") as f:
        json.dump({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "corpora": base_rows, "tools": base_tools}, f, indent=1)
    log("baseline: %d corpora snapshotted" % len(base_rows))
    n_back = backfill_withdrawn()

    pid = find_server_pid()
    if not pid:
        log("ABORT: no server process found by /proc scan")
        return 2
    log("SIGKILL server pid %d" % pid)
    os.kill(pid, signal.SIGKILL)
    time.sleep(1)
    log("starting server detached (stderr -> server.log)")
    with open(os.path.join(BASE, "server.log"), "a") as lf:
        subprocess.Popen([PY, SERVER], cwd=BASE, stdout=lf,
                         stderr=subprocess.STDOUT,
                         start_new_session=True)

    up = False
    for i in range(120):            # load window: minutes at 44 corpora
        if ship_lib.health():
            up = True
            break
        time.sleep(10)
    if not up:
        log("ABORT: health never returned within the load window")
        return 3
    log("health up after ~%ds" % (i * 10))

    # surface verify — health alone proves nothing (stale-surface trap)
    sid2 = ship_lib.session("ship-after-seq-post")
    tools2, _ = ship_lib.rpc({"jsonrpc": "2.0", "id": 31, "method": "tools/list"}, sid2)
    rec_props = {}
    for t in tools2.get("result", {}).get("tools", []):
        if t["name"] == "records":
            rec_props = sorted(
                ((t.get("inputSchema") or {}).get("properties") or {}).keys())
    ok_after_seq_param = "after_seq" in rec_props
    log("surface: records() params = %s" % ",".join(rec_props))

    # behaviour on a REAL corpus over the wire
    sample = None
    for name in ("estate-councillor_interests", "estate-courts-jdo", "estate-courts"):
        try:
            r = ship_lib.call("records", {"corpus": name, "after_seq": -1,
                                          "limit": 2}, sid2, 32)
            if "records" in r:
                sample = (name, r)
                break
        except Exception as e:
            log("probe %s failed: %s" % (name, e))
    ok_after_seq = bool(sample and "next_after_seq" in sample[1]
                        and "max_seq" in sample[1])
    if sample:
        log("surface: records(after_seq) on %s -> %d recs, next_after_seq=%s "
            "max_seq=%s" % (sample[0], len(sample[1]["records"]),
                            sample[1].get("next_after_seq"),
                            sample[1].get("max_seq")))

    cx2 = snapshot(sid2)
    cx2_full = ship_lib.call("corpora", {}, sid2, 33)
    maxseq_ok = all("max_seq" in c for c in cx2_full.get("corpora", []))
    log("surface: corpora() max_seq on all corpora: %s" % maxseq_ok)

    ch = ship_lib.call("changes", {"corpus": "estate-councillor_interests",
                                   "since": ""}, sid2, 34)
    ev = [e for e in ch.get("events", []) if e.get("withdrawn_at")]
    ok_events = len(ev) == EXPECT_WITHDRAWN
    log("surface: estate-councillor_interests withdrawal events = %d (expect %d)"
        % (len(ev), EXPECT_WITHDRAWN))

    # zero-drift re-diff
    drift, shrank = [], []
    for name, b in base_rows.items():
        a = cx2.get(name)
        if not a:
            drift.append(name + " missing")
            continue
        if a["schema_hash"] != b["schema_hash"]:
            drift.append(name + " schema_hash " + str(b["schema_hash"])
                         + " -> " + str(a["schema_hash"]))
        if (a["records"] or 0) < (b["records"] or 0):
            shrank.append("%s %s -> %s" % (name, b["records"], a["records"]))
    grew = {n: (base_rows[n]["records"], cx2[n]["records"])
            for n in cx2 if n in base_rows
            and (cx2[n]["records"] or 0) > (base_rows[n]["records"] or 0)}
    log("re-diff: drift=%d shrank=%d grew=%d"
        % (len(drift), len(shrank), len(grew)))
    for d in drift:
        log("DRIFT " + d)
    for s in shrank:
        log("SHRANK " + s)

    ok = (not drift and not shrank and ok_after_seq_param and ok_after_seq
          and maxseq_ok and ok_events)
    with open(PROOF, "w") as f:
        json.dump({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "corpora_baseline": len(base_rows), "corpora_after": len(cx2),
                   "drift": drift, "shrank": shrank, "grew": grew,
                   "records_params": rec_props,
                   "after_seq_wire_ok": ok_after_seq,
                   "max_seq_all_corpora": maxseq_ok,
                   "withdrawn_events": len(ev),
                   "backfilled_ledger_rows": n_back,
                   "pass": ok}, f, indent=1)
    log("ship %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
