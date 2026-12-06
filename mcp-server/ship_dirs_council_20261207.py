#!/usr/bin/env python3
"""Ship proof: mount estate-whitepages + estate-yellow + council-meetings.

Zero-drift restart chain, abort-proof: every step appends to the log before
the next one runs. Baseline over JSON-RPC -> SIGKILL by explicit PID (from a
/proc argv+cwd scan, self excluded) -> watchdog revives -> poll /health ->
re-diff (zero schema drift on existing corpora, nothing shrank) + the three
new mounts listed with counts.
"""
import glob
import json
import os
import signal
import sys
import time

sys.path.insert(0, "/opt/data/qnz-mcp")
import ship_lib

LOG = "/opt/data/qnz-mcp/ship_dirs_council_20261207.log"
BASELINE = "/opt/data/qnz-mcp/ship_baseline_dirs_council.json"
PROOF = "/opt/data/qnz-mcp/ship_proof_dirs_council.json"
NEW = ("estate-whitepages", "estate-yellow", "council-meetings")


def log(msg):
    with open(LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg + "\n")


def snap():
    sid = ship_lib.session("ship")
    cx = ship_lib.call("corpora", {}, sid)
    rows = cx["corpora"] if isinstance(cx, dict) and "corpora" in cx else cx
    out = {}
    for r in rows:
        sch = r.get("schema") or {}
        out[r["name"]] = {
            "schema_hash": r.get("schema_hash") or sch.get("schema_hash"),
            "records": r.get("records"),
            "max_seq": r.get("max_seq"),
        }
    return out


def server_pid():
    me = os.getpid()
    hits = []
    for path in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            pid = int(path.split("/")[2])
            if pid == me:
                continue
            with open(path, "rb") as f:
                argv = f.read().replace(b"\0", b" ").decode("utf-8", "replace")
            if "qnz-mcp" in argv and "server.py" in argv:
                cwd = os.readlink("/proc/%d/cwd" % pid)
                hits.append((pid, cwd, argv.strip()))
        except Exception:
            continue
    return hits


def main():
    base = snap()
    json.dump(base, open(BASELINE, "w"), indent=1)
    log("baseline: %d corpora captured" % len(base))

    hits = server_pid()
    log("server candidates: %r" % (hits,))
    if len(hits) != 1:
        log("ABORT: expected exactly one server process, found %d" % len(hits))
        return 1
    pid = hits[0][0]
    os.kill(pid, signal.SIGKILL)
    log("SIGKILL sent to pid %d" % pid)

    t0 = time.time()
    up = False
    while time.time() - t0 < 1200:
        time.sleep(15)
        if ship_lib.health():
            # a healthy answer within seconds of the kill is a STALE instance
            if time.time() - t0 > 30:
                up = True
                log("health up after %.0fs" % (time.time() - t0))
                break
    if not up:
        log("ABORT: no healthy surface within 20 min")
        return 1

    # settle: allow the corpus load to finish binding (health binds early is
    # unusual here but give one more minute) then snapshot
    time.sleep(30)
    after = snap()
    drift, shrank, grew = [], [], []
    for name, b in base.items():
        a = after.get(name)
        if a is None:
            drift.append(name + " (missing after restart)")
            continue
        if a["schema_hash"] != b["schema_hash"]:
            drift.append("%s schema %s -> %s" % (name, b["schema_hash"], a["schema_hash"]))
        if a["records"] < b["records"]:
            shrank.append("%s %s -> %s" % (name, b["records"], a["records"]))
        elif a["records"] > b["records"]:
            grew.append("%s %s -> %s" % (name, b["records"], a["records"]))
    missing = [n for n in NEW if n not in after]
    newcounts = {n: after.get(n, {}).get("records") for n in NEW}
    ok = not drift and not shrank and not missing and all(
        isinstance(v, int) and v > 0 for v in newcounts.values())
    proof = {
        "baseline_corpora": len(base),
        "after_corpora": len(after),
        "drift": drift,
        "shrank": shrank,
        "grew": grew,
        "new_mounts": newcounts,
        "missing_new": missing,
        "result": "PASS" if ok else "FAIL",
    }
    json.dump(proof, open(PROOF, "w"), indent=1)
    log("re-diff: %s grew=%d %r new=%r" % (proof["result"], len(grew), grew, newcounts))
    print(json.dumps(proof, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
